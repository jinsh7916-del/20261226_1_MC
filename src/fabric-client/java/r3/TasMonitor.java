package r3;

import com.google.gson.*;
import java.io.IOException;
import java.nio.file.*;
import java.util.*;
import static r3.Lab.fields;

/**
 * Paused, post-frame state at t, before dequeuing any operations for t.
 * Only observations and the proposed row enter this class. Never changes a key.
 */
final class TasMonitor {
    private final Path dir;
    private final long base;
    private final Deque<Map<String,Object>> recent = new ArrayDeque<>();
    private final Deque<double[]> travel = new ArrayDeque<>();
    private long last = -2;
    private double[] prev, waypoint;
    private double floorHealth;
    private int slowRun, wallRun, towardTicks;
    private String mode = "auto", dimension = "", safe = "";

    TasMonitor(Path dir, TasIO io, long base) {
        this.dir = dir;
        this.base = base;
    }

    void start(JsonObject q) {
        String m = q.has("monitor") ? q.get("monitor").getAsString() : "auto";
        if (!Set.of("auto","travel","mine","align","wait","trade","combat","off").contains(m))
            throw new IllegalArgumentException("bad_monitor_mode");
        double[] w = q.has("waypoint") ? Lab.JSON.fromJson(q.get("waypoint"),double[].class) : null;
        if (w != null && (w.length!=2 || !Double.isFinite(w[0]) || !Double.isFinite(w[1])))
            throw new IllegalArgumentException("waypoint_requires_x_z");
        // Splitting a walk across short requests must not restart the collision clock.
        if (!Arrays.equals(w,waypoint)) towardTicks=0;
        mode = m;
        floorHealth = q.has("pauseHealth") ? q.get("pauseHealth").getAsDouble() : 0;
        waypoint = w;
        if (q.has("safeCheckpoint")) safe=q.get("safeCheckpoint").getAsString();
    }

    private static String stack(List<?> stacks, int slot) {
        for (Object entry : stacks) {
            Object[] st = (Object[])entry;
            if ((int)st[0]==slot) return (String)st[1];
        }
        return "air";
    }

    private static String expect(JsonObject required, Map<String,Object> s, Map<?,?> hit) {
        for (Map.Entry<String,JsonElement> entry : required.entrySet()) {
            String key = entry.getKey();
            JsonElement wanted = entry.getValue();
            if (key.equals("items")) {
                for (Map.Entry<String,JsonElement> item : wanted.getAsJsonObject().entrySet()) {
                    int n=0;
                    for (Object o : (List<?>)s.get("inventory")) {
                        Object[] st = (Object[])o;
                        if (st[1].equals(item.getKey())) n+=(int)st[2];
                    }
                    if (n<item.getValue().getAsInt())
                        return "missing_item "+item.getKey()+" have="+n+" need="+item.getValue();
                }
            } else if (key.equals("slot")) {
                JsonArray a = wanted.getAsJsonArray();
                int slot = a.get(0).getAsInt();
                if (slot<0 || slot>=(int)s.get("slotCount")) return "invalid_slot "+slot;
                String found = stack((List<?>)s.get("slots"),slot);
                if (!a.get(1).getAsString().equals(found))
                    return "wrong_slot "+slot+" expected="+a.get(1)+" actual="+found;
            } else {
                Object got = key.equals("target") ? hit.get("block") :
                             key.equals("targetPos") ? hit.get("pos") : s.get(key);
                if (got==null || !wanted.equals(Lab.JSON.toJsonTree(got)))
                    return "expected_"+key+" "+wanted+" actual="+Lab.JSON.toJson(got);
            }
        }
        return null;
    }

    private String interaction(Map<String,Object> s, JsonObject row, List<?> held) {
        Map<?,?> hit = (Map<?,?>)s.get("hit");
        if (row!=null && row.has("expect")) {
            String error = expect(row.getAsJsonObject("expect"),s,hit);
            if (error!=null) return error;
        }
        boolean screen = !"".equals(s.get("screen"));
        boolean attack = held.contains("key.attack");
        String tool = (String)s.get("hand");
        if (row!=null && row.has("ops")) for (JsonElement el : row.getAsJsonArray("ops")) {
            JsonArray op = el.getAsJsonArray();
            String verb = op.get(0).getAsString();
            if (verb.equals("close_screen") || verb.equals("click_slot")) {
                if (!screen || (int)s.get("syncId")==0 && !"InventoryScreen".equals(s.get("screen")))
                    return "missing_container "+verb;
                if (verb.equals("close_screen")) screen=false;
                else {
                    int slot=op.get(1).getAsInt();
                    if ((slot<0 && slot!=-999) || slot>=(int)s.get("slotCount"))
                        return "invalid_slot "+slot+" in "+s.get("handler");
                }
            } else if (verb.equals("hold") || verb.equals("tap")) {
                String key = op.get(1).getAsString();
                boolean press = verb.equals("tap") || op.get(2).getAsBoolean();
                if (press && screen) return "key_in_screen "+key+" "+s.get("screen");
                if (key.equals("key.attack")) attack=press;
                if (press && key.startsWith("key.hotbar."))
                    tool=stack((List<?>)s.get("inventory"),Integer.parseInt(key.substring(11))-1);
            }
        }
        if (attack && !screen && tool.equals("stick") &&
                Set.of("cobblestone","mossy_cobblestone","stone","iron_ore","gold_block",
                       "stone_bricks","netherrack").contains(String.valueOf(hit.get("block"))))
            return "wrong_tool stick -> "+hit.get("block");
        return null;
    }

    private static double[] direction(Map<String,Object> s, List<?> held) {
        int f=(held.contains("key.forward")?1:0)-(held.contains("key.back")?1:0);
        int l=(held.contains("key.left")?1:0)-(held.contains("key.right")?1:0);
        double yaw=Math.toRadians(((Number)s.get("yaw")).doubleValue());
        double norm=Math.max(1,Math.hypot(f,l));
        return new double[]{(l*Math.cos(yaw)-f*Math.sin(yaw))/norm,(f*Math.cos(yaw)+l*Math.sin(yaw))/norm};
    }

    // Use actual replicated blocks. Names are observations, not assumptions
    // about the collision shapes of slabs, panes, fluids, open doors, etc.
    private static Map<String,Object> column(Map<String,Object> s, double[] p, int dx, int dz) {
        String[] blocks={"air","air","air","air"};
        for (Object row : (List<?>)s.get("nearbyBlocks")) {
            Object[] b = row instanceof Object[] ? (Object[])row : ((List<?>)row).toArray();
            if (((Number)b[0]).intValue()==dx && ((Number)b[2]).intValue()==dz) {
                int i=((Number)b[1]).intValue()+1;
                if (i>=0 && i<4) blocks[i]=(String)b[3];
            }
        }
        return fields("pos",new int[]{(int)Math.floor(p[0])+dx,(int)Math.floor(p[1]),(int)Math.floor(p[2])+dz},
            "support",blocks[0],"feet",blocks[1],"head",blocks[2],"jump",blocks[3]);
    }

    private void resetWalk() {
        travel.clear();
        towardTicks=0;
    }

    private void resetMotion() {
        resetWalk();
        slowRun=wallRun=0;
    }

    private void note(long t, String kind, double[] p, int hits) throws IOException {
        Files.writeString(dir.resolve("monitor-notes.jsonl"), Lab.JSON.toJson(
            fields("global",base+t,"local",t,"mode",mode,"kind",kind,"feet",p,
                   "slowCollisions",hits,"consecutiveSlow",slowRun,"wallTicks",wallRun))+"\n",
            StandardOpenOption.CREATE,StandardOpenOption.APPEND);
    }

    private String movement(Map<String,Object> s, double[] p, List<?> held, long t) throws IOException {
        if (mode.equals("off") || prev==null || !"".equals(s.get("screen")) || (boolean)s.get("water") ||
                Collections.disjoint(held,List.of("key.forward","key.back","key.left","key.right"))) {
            resetMotion();
            return null;
        }
        double dx=p[0]-prev[0], dz=p[2]-prev[2], speed=Math.hypot(dx,dz);
        boolean wall=(boolean)s.get("collision"), blocked=wall && speed<.055;
        slowRun=blocked ? slowRun+1 : 0;
        // Mining tunnels involves long holds and short pauses between block
        // breaks. Give real attacks, shield use and knockback extra time, but
        // never exempt a whole playback request merely because it says combat.
        if ((boolean)s.get("breaking") || held.contains("key.attack") || held.contains("key.use")
                || ((Number)s.get("hurt")).intValue()>0) {
            resetWalk();
            wallRun=0;
            if (slowRun>=40 && !(boolean)s.get("breaking")) return "stuck during interaction "+slowRun;
            return null;
        }
        wallRun=wall ? wallRun+1 : 0;
        if (waypoint!=null) towardTicks++;
        double[] dir=direction(s,held);
        boolean roof = held.contains("key.jump") && (boolean)s.get("verticalCollision")
                       && !(boolean)s.get("ground") && p[1]>=prev[1];
        travel.addLast(new double[]{p[0],p[2],dx,dz,blocked?1:0,roof?1:0,speed,
                                    dx*dir[0]+dz*dir[1],p[1]});
        if (travel.size()>30) travel.removeFirst();
        int hits=0, roofs=0, reversals=0, remaining=travel.size();
        double[] before=null, origin=travel.getFirst();
        double length=0, projected=0, wallY=p[1], net=Math.hypot(p[0]-origin[0],p[2]-origin[1]);
        for (double[] point : travel) {
            if (remaining==16) wallY=point[8];
            if (remaining<=16) projected+=point[7];
            if (remaining--<=10) hits+=point[4];
            roofs+=point[5];
            if (before!=null && before[2]*point[2]+before[3]*point[3]<-.0025) reversals++;
            before=point;
            length+=point[6];
        }
        if (blocked && hits==4) note(t,"slow_contact",p,hits);
        if (wallRun==10) note(t,"wall_contact",p,hits);
        boolean align=mode.equals("align") || held.contains("key.sneak") && !mode.equals("travel");
        if (align && blocked && hits==8) note(t,"short_alignment",p,hits);
        if (blocked && hits>=8 && (!align || slowRun>=14))
            return "stuck "+hits+"/10 collision and speed<0.055";
        if (wallRun>=16 && projected<.45 && Math.abs(p[1]-wallY)<.4) return "wall_no_forward_progress";
        if (roof && roofs>=2 && net<1.1) return "repeated_low_ceiling";
        if (travel.size()==30) {
            if (reversals>=4 && length>1.5 && net<.7) return "oscillating";
            if (waypoint!=null && towardTicks>=30) {
                double initial=Math.hypot(origin[0]-waypoint[0],origin[1]-waypoint[1]);
                double now=Math.hypot(p[0]-waypoint[0],p[2]-waypoint[1]);
                if (now>1 && initial-now<.15) return "waypoint_no_progress";
            }
        }
        return null;
    }

    String check(Map<String,Object> s, JsonObject next) throws IOException {
        long t=((Number)s.get("t")).longValue();
        double[] p=(double[])s.get("feet");
        List<?> held=(List<?>)s.get("held");
        boolean repeat=last==t;
        if ((!repeat && last+1!=t) || !dimension.equals(s.get("dimension"))) {
            prev=null;
            resetMotion();
        }
        if (repeat && !recent.isEmpty()) recent.removeLast();
        recent.addLast(fields("global",base+t,"local",t,"frame",t,"mode",mode,"state",s,"proposed",next));
        if (recent.size()>61) recent.removeFirst();
        String why=repeat ? null : movement(s,p,held,t);
        if(s.get("serverHealth") instanceof Number
                && ((Number)s.get("serverHealth")).doubleValue()<=floorHealth)
            why="low_health "+s.get("serverHealth");
        prev=p;
        last=t;
        dimension=(String)s.get("dimension");
        if (why==null && !mode.equals("off")) {
            try { why=interaction(s,next,held); }
            catch (RuntimeException e) { why="invalid_monitor_input "+e; }
        }
        if (why!=null) {
            double[] dir=direction(s,held);
            Map<String,Object> clearance=fields("current",column(s,p,0,0),
                "front",column(s,p,(int)Math.round(dir[0]),(int)Math.round(dir[1])));
            Path file=this.dir.resolve("monitor-"+(base+t)+"-"+UUID.randomUUID()+".json");
            Files.writeString(file,Lab.JSON.toJson(fields("global",base+t,"local",t,"frame",t,
                "video","window.mp4","safeCheckpoint",safe,"reason",why,"mode",mode,
                "feet",p,"velocity",s.get("velocity"),"held",held,"clearance",clearance,
                "waypoint",waypoint,"consecutiveSlow",slowRun,"history",recent)),StandardOpenOption.CREATE_NEW);
            resetMotion();
            Files.writeString(this.dir.resolve("monitor.jsonl"),Lab.JSON.toJson(fields("global",base+t,
                "local",t,"reason",why,"file",file.getFileName().toString()))+"\n",
                StandardOpenOption.CREATE,StandardOpenOption.APPEND);
        }
        return why;
    }
}
