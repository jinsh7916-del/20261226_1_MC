package r3;

import java.io.IOException;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import net.minecraft.client.MinecraftClient;
import net.minecraft.network.ClientConnection;
import net.minecraft.server.integrated.IntegratedServer;
import net.minecraft.server.network.ServerPlayerEntity;
import net.minecraft.server.world.ServerWorld;
import net.minecraft.util.math.ChunkPos;
import r3.mixin.FixedChannel;

/** Active only inside a marker-checked restore. No command, input or trajectory reads. */
public final class FixedWorld {
    static final int WARMUP=34; // age 36 + 34 = historical matched pair's age 70
    private static final String MODE=System.getProperty("r3.fixed","");
    // Separate from A/B/C. Lock the two clocks and fence the local connection,
    // but let vanilla own all RNGs (including entity identity after relog).
    private static final boolean LINE=MODE.equals("line");
    static final long BASE=Long.getLong("tas.base",0L);
    private static final boolean BIRTH=Boolean.getBoolean("tas.birth");
    static int warmup() { return LINE && !BIRTH ? 0 : WARMUP; }
    static long initialAge() { return LINE && !BIRTH ? 70+BASE : 36; }
    public static boolean line() { return active && LINE; }
    public static boolean fenced() { return line() || randomized(); }
    private static volatile boolean active;
    static volatile String status="waiting_for_login";
    static Path directory;
    private static boolean configured;
    public static boolean observing() { return active && !LINE; }
    public static boolean locked() { return active && !MODE.equals("A"); }
    public static boolean randomized() { return active && MODE.equals("C"); }
    static void open(Path dir) throws IOException {
        if(MODE.isEmpty()) return;
        if(!Set.of("A","B","C","line").contains(MODE) || !"restore".equals(System.getProperty("tas.source"))
                || !Files.isRegularFile(LINE ? dir.resolve("line-run.json") : dir.resolve("fixed-run.json")))
            throw new IOException("fixed_restore_only");
        if(LINE && (BASE<0 || (BIRTH && BASE!=0))) throw new IOException("invalid_line_base");
        directory=dir;
        if(!LINE) ServerTrace.open(dir);
        active=true;
    }
    static void close() {
        if(!active) return;
        active=false;
        if(!LINE) ServerTrace.close();
    }

    // Vanilla's outer runServer loop continues to run tasks and prepare chunks.
    // Only login/network ticks are needed to exchange the initial play packets.
    static boolean login(IntegratedServer server) {
        if(!locked()) return true;
        if(!configured) {
            if(server.getTicks()!=0 || server.getOverworld().getTime()!=initialAge() ||
               server.getSaveProperties().getGeneratorOptions().getSeed()!=1764513580L || server.isRemote())
                throw new IllegalStateException("unexpected_birth");
            if(LINE && BIRTH) server.setDifficulty(net.minecraft.world.Difficulty.NORMAL,false);
            if(LINE && server.getSaveProperties().getDifficulty()!=net.minecraft.world.Difficulty.NORMAL)
                throw new IllegalStateException("line_difficulty");
            server.getPlayerManager().setViewDistance(4); // vanilla renderDistance 5 minus 1
            configured=true;
        }
        if(server.getCurrentPlayerCount()==0) server.getNetworkIo().tick();
        if(server.getCurrentPlayerCount()==1) {
            drain(server);
            status="joined_queued_"+server.getOverworld().getChunkManager().getPendingTasks();
        }
        return false;
    }
    static boolean clientReady(MinecraftClient c) {
        ChunkPos center=new ChunkPos(c.player.getBlockPos());
        for(int x=-1;x<=1;x++) for(int z=-1;z<=1;z++)
            if(!c.world.isChunkLoaded(center.x+x,center.z+z)) return false;
        return true;
    }
    static boolean arm(IntegratedServer server) {
        drain(server);
        ServerPlayerEntity p=player(server);
        if(server.getTicks()!=0 || server.getOverworld().getTime()!=initialAge())
            throw new IllegalStateException("clock_changed_before_arm");
        if(!((ServerWorld)p.world).getChunkManager().shouldTickEntity(p)) {
            // A client chunk packet can arrive before the entity-ticking future.
            // Leave the gate closed and recheck after vanilla pumps its task queues.
            if(line() && !BIRTH) {
                status="waiting_for_entity_ticking_chunk";
                return false;
            }
            throw new IllegalStateException("birth_chunk_not_ready");
        }
        if(observing()) ServerTrace.sample(server,-WARMUP);
        return true;
    }
    static void check(MinecraftClient c,int tick,long age) throws IOException {
        if(!active) return;
        ServerPlayerEntity p=player(c.getServer());
        boolean synced=p.getUuid().equals(c.player.getUuid()) && p.getPos().equals(c.player.getPos());
        boolean loaded=clientReady(c);
        Files.writeString(directory.resolve("control.json"),Lab.JSON.toJson(Lab.fields(
            "group",MODE,"serverTick",tick,"age",age,"clientTime",c.world.getTime(),
            "warmup",locked()?warmup():0,"client3x3",loaded,"positionSynced",synced,
            "clientFeet",Observation.xyz(c.player.getPos()),"serverFeet",Observation.xyz(p.getPos()),
            "chunkWorker",randomized()?"serial":"vanilla","networkBarrier",fenced()?"every_tick":locked()?"warmup":"none",
            "phase","server t=0 pre-input, t=k after input k-1; client t=k before input k")));
        if(locked() && (tick!=warmup() || age!=initialAge()+warmup() || !loaded || !synced || c.isPaused() || c.currentScreen!=null))
            throw new IOException("fixed_t0_guard");
    }
    static ServerPlayerEntity player(IntegratedServer s) {
        if(s.getCurrentPlayerCount()!=1) throw new IllegalStateException("expected_single_player");
        return s.getPlayerManager().getPlayerList().get(0);
    }

    // Drain only tickets issued by the vanilla chunk manager. Never request a new chunk here.
    static void drain(IntegratedServer s) {
        long start=System.nanoTime();
        for(ServerWorld world:s.getWorlds()) {
            while(world.getChunkManager().executeQueuedTasks()) {
                if(System.nanoTime()-start>60000000000L)
                    throw new IllegalStateException("chunk_drain_timeout_"+world.getRegistryKey());
            }
        }
    }
    // Keep nested priority/light tasks FIFO without recursive scheduling on a worker pool.
    public static final class Serial implements Executor {
        private final ArrayDeque<Runnable> work=new ArrayDeque<>();
        private boolean processing;
        public synchronized void execute(Runnable r) {
            work.addLast(r);
            if(processing) return;
            processing=true;
            try { while(!work.isEmpty()) work.removeFirst().run(); }
            finally { processing=false; }
        }
    }

    // Fence both Netty LocalChannel event loops, then enqueue a marker behind the receiver's
    // normal PacketListener tasks. Nothing is sent, duplicated or inspected by this barrier.
    private static void fence(ClientConnection connection) {
        if(!connection.isLocal() || !connection.isOpen()) throw new IllegalStateException("nonlocal_channel");
        var loop=((FixedChannel)connection).r3Channel().eventLoop();
        if(loop.inEventLoop()) throw new IllegalStateException("wrong_barrier_thread");
        try { loop.submit(()->{}).get(10,TimeUnit.SECONDS); }
        catch(Exception ex) { throw new IllegalStateException("local_channel_timeout",ex); }
    }
    private static volatile ClientConnection clientChannel,serverChannel;
    static void finishClient(MinecraftClient c,Runnable done) {
        IntegratedServer s=c.getServer();
        if(clientChannel==null) {
            clientChannel=c.getNetworkHandler().getConnection();
            serverChannel=player(s).networkHandler.connection;
        }
        fence(clientChannel);
        fence(serverChannel);
        s.execute(done);
    }
    static void finishServer(IntegratedServer s,MinecraftClient c,Runnable done) {
        fence(serverChannel);
        fence(clientChannel);
        c.execute(done);
    }
}
