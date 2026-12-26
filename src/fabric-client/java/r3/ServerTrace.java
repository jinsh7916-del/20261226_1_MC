package r3;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.*;
import java.util.*;
import net.minecraft.entity.*;
import net.minecraft.entity.mob.MobEntity;
import net.minecraft.entity.player.PlayerEntity;
import net.minecraft.entity.projectile.ProjectileEntity;
import net.minecraft.item.ItemStack;
import net.minecraft.server.integrated.IntegratedServer;
import net.minecraft.server.network.ServerPlayerEntity;
import net.minecraft.server.world.*;
import net.minecraft.util.math.*;
import r3.mixin.TraceStorage;
import static r3.Lab.fields;
import static r3.Observation.*;

/** Server-thread snapshots. Read existing entities and holder futures only. */
public final class ServerTrace {
    private static PrintWriter server,warm,orders,regions,life;
    private static String prevOrder="",prevRegion="";
    private static final ArrayList<String> order=new ArrayList<>();
    private static final ArrayList<Object> events=new ArrayList<>(), pushes=new ArrayList<>(), actions=new ArrayList<>();
    private static final IdentityHashMap<Entity,List<String>> senses=new IdentityHashMap<>();
    private static final Set<Entity> first=Collections.newSetFromMap(new IdentityHashMap<>());
    private static final Map<String,Integer> loads=new HashMap<>();
    private static final MessageDigest digest;
    static {
        try { digest=MessageDigest.getInstance("SHA-256"); }
        catch(Exception e) { throw new ExceptionInInitializerError(e); }
    }
    private static String hash(String text) {
        return Base64.getEncoder().withoutPadding().encodeToString(digest.digest(text.getBytes(StandardCharsets.UTF_8)));
    }
    private static PrintWriter file(Path dir,String name) throws IOException {
        return new PrintWriter(Files.newBufferedWriter(dir.resolve(name+".jsonl"), StandardOpenOption.CREATE_NEW));
    }
    static void open(Path dir) throws IOException {
        server=file(dir,"server"); warm=file(dir,"warmup"); life=file(dir,"lifecycle");
        orders=file(dir,"order"); regions=file(dir,"chunks");
    }
    static void close() {
        for(PrintWriter p:List.of(server,warm,orders,regions,life)) p.close();
    }
    public static void event(String op,Entity e) {
        if(!FixedWorld.observing()) return;
        String id=e.getUuidAsString();
        if(op.equals("load")) {
            first.add(e);
            loads.merge(id,1,Integer::sum);
        } else first.remove(e);
        events.add(new Object[]{op,e.world.getRegistryKey().getValue().getPath(),type(e),id,
            loads.getOrDefault(id,0),xyz(e.getPos()),xyz(e.getVelocity()),e.age,FixedRandom.entity(e)});
    }
    public static void update(Entity e) {
        if(!FixedWorld.observing()) return;
        order.add(e.getUuidAsString());
        if(first.contains(e)) event("first",e);
    }
    public static void sense(LivingEntity e,String kind) {
        if(FixedWorld.observing()) senses.computeIfAbsent(e,k->new ArrayList<>()).add(kind);
    }
    public static void action(String kind,BlockPos pos,Direction side) {
        actions.add(new Object[]{kind,xyz(pos),side.name()});
    }
    public static void push(Entity a,Entity b,Vec3d before) {
        Entity mob=a instanceof PlayerEntity?b:a, p=mob==a?b:a;
        pushes.add(new Object[]{type(mob),mob.getUuidAsString(),xyz(before),xyz(p.getVelocity()),
            xyz(mob.getPos()),xyz(p.getPos())});
    }

    private static Object behavior(MobEntity mob) {
        var nav=mob.getNavigation();
        var path=nav.getCurrentPath();
        var target=mob.getTarget();
        var brain=mob.getBrain();
        List<String> tasks=new ArrayList<>();
        for(var task:brain.getRunningTasks()) tasks.add(task.getClass().getSimpleName());
        Collections.sort(tasks);
        return new Object[]{target==null?"":target.getUuidAsString(),
            nav.getTargetPos()==null?null:xyz(nav.getTargetPos()),
            path==null?null:new Object[]{xyz(path.getTarget()),path.getCurrentNodeIndex(),path.getLength(),path.reachesTarget()},
            brain.getFirstPossibleNonCoreActivity().map(a->a.getId()).orElse(""),tasks,
            senses.containsKey(mob)?senses.get(mob):new String[0],mob.isAiDisabled(),mob.yaw,mob.pitch};
    }
    private static Object stack(int slot,ItemStack st) {
        return new Object[]{slot,item(st),st.getCount(),st.getDamage()};
    }
    private static String change(PrintWriter log,long t,String data,String previous) {
        String sum=hash(data);
        if(!sum.equals(previous)) {
            log.println("{\"t\":"+t+",\"sha256\":\""+sum+"\",\"data\":"+data+"}");
            if(log.checkError()) throw new IllegalStateException("fixed_detail_write");
        }
        return sum;
    }
    // List every full chunk and distinguish border, block-ticking and entity-ticking.
    private static Object chunks(ServerWorld world) {
        var cm=world.getChunkManager();
        long[] packed=new long[Math.max(64,cm.getLoadedChunkCount()+1)];
        int n=0;
        for(ChunkHolder h:((TraceStorage)cm.threadedAnvilChunkStorage).r3Holders()) {
            var border=h.getBorderFuture().getNow(null);
            if(border==null || !border.left().isPresent()) continue;
            var active=h.getEntityTickingFuture().getNow(null);
            int level=active!=null && active.left().isPresent()?3:h.getWorldChunk()!=null?2:1;
            if(n==packed.length) packed=Arrays.copyOf(packed,n*2);
            packed[n++]=BlockPos.asLong(h.getPos().x,level,h.getPos().z);
        }
        Arrays.sort(packed,0,n);
        return Arrays.copyOf(packed,n);
    }
    static void sample(IntegratedServer s,long t) {
        if(!s.isOnThread()) throw new IllegalStateException("wrong_sample_thread");
        ServerPlayerEntity p=FixedWorld.player(s);
        Map<String,Object> row=fields("t",t,"clock",new long[]{s.getTicks(),s.getOverworld().getTime()},
            "dimension",p.world.getRegistryKey().getValue().toString(),
            "motion",new Object[]{xyz(p.getPos()),xyz(p.getVelocity()),p.isOnGround(),p.yaw,p.pitch,p.getHealth()});
        List<Object> inv=new ArrayList<>(),slots=new ArrayList<>();
        for(int i=0;i<p.inventory.size();i++) if(!p.inventory.getStack(i).isEmpty())
            inv.add(stack(i,p.inventory.getStack(i)));
        row.put("inventory",inv);
        var menu=p.currentScreenHandler;
        for(int i=0;i<menu.slots.size();i++) if(!menu.getSlot(i).getStack().isEmpty())
            slots.add(stack(i,menu.getSlot(i).getStack()));
        row.put("screen",new Object[]{menu.getClass().getSimpleName(),menu.syncId,p.inventory.selectedSlot,
            stack(-1,p.inventory.getCursorStack()),slots});
        row.put("interactions",actions);
        List<Object> mobs=new ArrayList<>(),drops=new ArrayList<>(),shots=new ArrayList<>();
        Map<String,Object> ai=new TreeMap<>(),rng=new TreeMap<>(),loaded=new TreeMap<>();
        Box box=p.getBoundingBox().expand(24);
        List<Entity> nearby=new ArrayList<>();
        for(ServerWorld w:s.getWorlds()) {
            String dim=w.getRegistryKey().getValue().getPath();
            loaded.put(dim,chunks(w));
            rng.put(dim,FixedRandom.world(w));
            if(w==p.world) for(Entity e:w.iterateEntities())
                if(e!=p && !e.removed && (box.intersects(e.getBoundingBox()) || e instanceof ProjectileEntity)) nearby.add(e);
        }
        nearby.sort(Comparator.comparing(Entity::getUuidAsString));
        rng.put("player",FixedRandom.entity(p));
        for(Entity e:nearby) {
            String id=e.getUuidAsString();
            double[] pos=xyz(e.getPos()),v=xyz(e.getVelocity());
            if(e instanceof LivingEntity) {
                mobs.add(new Object[]{type(e),id,pos,v,e.age,e.isOnGround(),((LivingEntity)e).getHealth()});
                if(e instanceof MobEntity) ai.put(id,behavior((MobEntity)e));
            } else if(e instanceof ItemEntity) {
                ItemStack st=((ItemEntity)e).getStack();
                drops.add(new Object[]{item(st),st.getCount(),pos,v,id,e.age});
            } else if(e instanceof ProjectileEntity) shots.add(new Object[]{type(e),id,pos,v,e.age});
            if(FixedWorld.randomized()) rng.put(id,FixedRandom.entity(e));
        }
        row.put("mobs",mobs); row.put("drops",drops); row.put("projectiles",shots);
        row.put("behavior",ai); row.put("contacts",pushes); row.put("rng",rng);
        row.put("streams",FixedRandom.extra());
        row.put("order",prevOrder=change(orders,t,Lab.JSON.toJson(order),prevOrder));
        row.put("chunks",prevRegion=change(regions,t,Lab.JSON.toJson(loaded),prevRegion));
        if(!events.isEmpty()) {
            // Preserve arrival order in the sidecar. Within a sample compare each
            // identity's history, not the interleaving of unrelated loads.
            change(life,t,Lab.JSON.toJson(events),"");
            events.sort(Comparator.comparing(e->(String)((Object[])e)[3]));
        }
        row.put("lifecycle",events);
        PrintWriter out=t<0?warm:server;
        out.println(Lab.JSON.toJson(row));
        if(out.checkError()) throw new IllegalStateException("fixed_server_write");
        events.clear(); pushes.clear(); actions.clear(); order.clear(); senses.clear();
    }
}
