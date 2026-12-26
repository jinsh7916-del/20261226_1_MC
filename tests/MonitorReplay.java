import com.google.gson.*;
import java.nio.file.*;
import java.util.*;

/** Standalone Java 11 source-mode test. Exercise the built monitor, without a client. */
class MonitorReplay {
    static final Gson GSON = new Gson();
    static void require(boolean ok, Object what) {
        if (!ok) throw new AssertionError(what);
    }

    // Observation uses primitive arrays and Integer ids, not lists of Doubles.
    @SuppressWarnings("unchecked")
    static Map<String,Object> sample(String line) {
        JsonObject obj = GSON.fromJson(line,JsonObject.class);
        Map<String,Object> s = GSON.fromJson(obj,Map.class);
        s.put("feet",GSON.fromJson(obj.get("feet"),double[].class));
        for (String key:List.of("syncId","slotCount")) s.put(key,obj.get(key).getAsInt());
        for (String key:List.of("slots","inventory")) {
            List<Object[]> rows = new ArrayList<>();
            for (JsonElement e:obj.getAsJsonArray(key)) {
                JsonArray a = e.getAsJsonArray();
                rows.add(new Object[]{a.get(0).getAsInt(),a.get(1).getAsString(),a.get(2).getAsInt(),a.get(3).getAsInt()});
            }
            s.put(key,rows);
        }
        return s;
    }

    /** Exercise every selected input of the first clear in its original playback
     * mode, using the state after the preceding input. No old file is written.
     * Continue through an alert so independent problems later on are visible. */
    static void replayClear(Path index, Path output, java.lang.reflect.Constructor<?> ctor,
                            java.lang.reflect.Method start, java.lang.reflect.Method check) throws Exception {
        Files.createDirectory(output);
        JsonObject manifest=GSON.fromJson(Files.readString(index),JsonObject.class);
        Path root=index.getParent().getParent().getParent().resolve("runs/tas-step1");
        int inputs=0, requests=0, combat=0, mining=0, menus=0;
        Map<String,Object> stopped=null;
        for (JsonElement el:manifest.getAsJsonArray("segments")) {
            JsonObject seg=el.getAsJsonObject();
            Path f=root.resolve(seg.get("run").getAsString());
            int base=seg.get("start").getAsInt(), limit=seg.getAsJsonArray("inputs").get(1).getAsInt();
            require(inputs==base,seg);
            Object monitor=ctor.newInstance(output,null,(long)base);
            Map<Integer,JsonObject> starts=new HashMap<>();
            try (var events=Files.newBufferedReader(f.resolve("events.jsonl"))) {
                for (String line;(line=events.readLine())!=null;) {
                    JsonObject e=GSON.fromJson(line,JsonObject.class);
                    if (!"request".equals(e.get("event").getAsString())) continue;
                    JsonObject q=e.getAsJsonObject("q");
                    if (!"play".equals(q.get("op").getAsString())) continue;
                    int t=e.get("t").getAsInt();
                    if (t<limit) starts.put(t,q);
                }
            }
            String mode="auto";
            try (var states=Files.newBufferedReader(f.resolve("states.jsonl"));
                 var rows=Files.newBufferedReader(f.resolve("inputs.jsonl"))) {
                for (int i=0;i<limit;i++,inputs++) {
                    Map<String,Object> s=sample(states.readLine());
                    JsonObject row=GSON.fromJson(rows.readLine(),JsonObject.class);
                    require(row.get("t").getAsInt()==i && ((Number)s.get("t")).intValue()==i
                            && ((Number)s.get("global")).intValue()==inputs,inputs);
                    if (starts.containsKey(i)) {
                        // The last movement of the old request and the first
                        // interaction of the new request share a frame.
                        if (i>0) check.invoke(monitor,s,null);
                        JsonObject q=starts.get(i);
                        start.invoke(monitor,q);
                        mode=q.has("monitor")?q.get("monitor").getAsString():"auto";
                        requests++;
                    }
                    if ("combat".equals(mode)) combat++;
                    if ((boolean)s.get("breaking")) mining++;
                    if (!"".equals(s.get("screen"))) menus++;
                    check.invoke(monitor,s,row);
                    if (inputs==13938) stopped=s;
                }
            }
        }
        require(inputs==manifest.get("end").getAsInt(),inputs);
        System.out.printf("clear inputs=%d requests=%d combat=%d breaking=%d menus=%d%n",
                          inputs,requests,combat,mining,menus);
        require(stopped!=null,"Missing test position");
        exerciseMotion(stopped,Files.createDirectory(output.resolve("scenarios")),ctor,start,check);
    }

    static void exerciseMotion(Map<String,Object> basis, Path out, java.lang.reflect.Constructor<?> ctor,
                               java.lang.reflect.Method start, java.lang.reflect.Method check) throws Exception {
        for (String scenario:List.of("labels","alignment","mine","shield","lowRoof","wall","waypoint","progress","oscillate")) {
            Object monitor=ctor.newInstance(out,null,0L);
            JsonObject q=new JsonObject();
            q.addProperty("monitor",scenario.equals("alignment")?"align":"combat");
            if (scenario.equals("waypoint") || scenario.equals("progress"))
                q.add("waypoint",GSON.fromJson("[-12,0]",JsonArray.class));
            start.invoke(monitor,q);
            Map<String,Object> s=new HashMap<>(basis);
            int alarm=-1;
            String why="";
            for (int t=0;t<=50;t++) {
                s.put("t",t);
                s.put("global",t);
                s.put("feet",new double[]{0,50,0});
                switch (scenario) {
                    case "labels":
                        q.addProperty("monitor",List.of("combat","trade","wait","mine","auto").get(t%5));
                        start.invoke(monitor,q);
                        break;
                    case "mine":
                        s.put("held",List.of("key.forward","key.attack"));
                        s.put("breaking",true);
                        break;
                    case "shield":
                        s.put("held",List.of("key.forward","key.use"));
                        s.put("hand","shield");
                        if (t==20) s.put("held",List.of());
                        if (t>20) s.put("collision",false);
                        break;
                    case "lowRoof":
                        s.put("held",List.of("key.forward","key.jump"));
                        s.put("ground",false);
                        s.put("collision",false);
                        s.put("verticalCollision",t==2 || t==7);
                        break;
                    case "wall": s.put("feet",new double[]{0,50,.09*t}); break;
                    case "waypoint": case "progress":
                        s.put("collision",false);
                        s.put("feet",new double[]{(scenario.equals("progress")?-1:1)*.2*t,50,0});
                        break;
                    case "oscillate":
                        s.put("collision",false);
                        s.put("feet",new double[]{.2*(t%2),50,0});
                        break;
                }
                String result=(String)check.invoke(monitor,s,null);
                if (result!=null) { alarm=t; why=result; break; }
            }
            System.out.printf("%s alarm=%d %s%n",scenario,alarm,why);
            switch (scenario) {
                case "labels": require(alarm==8 && why.startsWith("stuck"),scenario); break;
                case "alignment": require(alarm==14 && why.startsWith("stuck"),scenario); break;
                case "lowRoof": require(alarm==7 && why.equals("repeated_low_ceiling"),scenario); break;
                case "wall": require(alarm==16 && why.equals("wall_no_forward_progress"),scenario); break;
                case "waypoint": require(alarm==30 && why.equals("waypoint_no_progress"),scenario); break;
                case "oscillate": require(alarm==30 && why.equals("oscillating"),scenario); break;
                default: require(alarm==-1,scenario);
            }
        }
    }

    public static void main(String[] args) throws Exception {
        Path input=Path.of(args[0]), output=Path.of(args[1]);
        // Source-file mode uses a different loader than the project jar.
        Class<?> c = Class.forName("r3.TasMonitor");
        var ctor = c.getDeclaredConstructor(Path.class,Class.forName("r3.TasIO"),long.class);
        var start = c.getDeclaredMethod("start",JsonObject.class);
        var check = c.getDeclaredMethod("check",Map.class,JsonObject.class);
        ctor.setAccessible(true); start.setAccessible(true); check.setAccessible(true);
        if (args.length==3) {
            replayClear(Path.of(args[2]),output.resolve("clear"),ctor,start,check);
            return;
        }
        Object monitor = ctor.newInstance(output,null,500L);
        JsonObject q = GSON.fromJson("{safeCheckpoint:'earlier'}",JsonObject.class);
        start.invoke(monitor,q);
        try (var states=Files.newBufferedReader(input.resolve("states.jsonl"));
             var inputs=Files.newBufferedReader(input.resolve("inputs.jsonl"))) {
            for (int i=0; i<=4083; ++i) {
                Map<String,Object> s=sample(states.readLine());
                JsonObject next=GSON.fromJson(inputs.readLine(),JsonObject.class);
                require(next.get("t").getAsInt()==i && ((Number)s.get("t")).intValue()==i,i);
                // After verifying the first pause, skip subsequent attack rows solely in
                // this offline movement test. The original recordings remain unchanged.
                if (i>3978 && i<4060) {
                    next=new JsonObject();
                    ((List<?>)s.get("held")).remove("key.attack");
                }
                String result=(String)check.invoke(monitor,s,next);
                if (i==3978) {
                    require("wrong_tool stick -> cobblestone".equals(result),result);
                    start.invoke(monitor,q);
                    var fix=GSON.fromJson("{expect:{hand:'stick',target:'cobblestone',items:{iron_pickaxe:1}}}",JsonObject.class);
                    require(check.invoke(monitor,s,fix)==null,"first replacement row must be accepted");
                } else if (i==4083) {
                    require(result!=null && result.startsWith("stuck 8/10"),result);
                    start.invoke(monitor,q);
                    var click=GSON.fromJson("{ops:[['click_slot',36,6,'SWAP']]}",JsonObject.class);
                    require(check.invoke(monitor,s,click).toString().startsWith("missing_container"),i);
                    start.invoke(monitor,q);
                    var missing=GSON.fromJson("{expect:{items:{ender_pearl:13}}}",JsonObject.class);
                    require(check.invoke(monitor,s,missing).toString().startsWith("missing_item"),i);
                } else require(result==null,i+" "+result);
            }
        }
        var events=Files.readAllLines(output.resolve("monitor.jsonl"));
        require(events.size()==4,events);
        for (String line:events) {
            JsonObject e=GSON.fromJson(line,JsonObject.class);
            JsonObject incident=GSON.fromJson(Files.readString(output.resolve(e.get("file").getAsString())),JsonObject.class);
            require(incident.getAsJsonArray("history").size()==61,line);
            require(incident.get("global").getAsLong()==incident.get("frame").getAsLong()+500,line);
            require("earlier".equals(incident.get("safeCheckpoint").getAsString()),line);
            System.out.println(e.get("local")+" "+e.get("reason"));
        }
    }
}
