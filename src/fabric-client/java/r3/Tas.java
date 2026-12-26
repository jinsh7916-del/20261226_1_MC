package r3;

import com.google.gson.*;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.gui.screen.*;
import net.minecraft.client.gui.screen.ingame.HandledScreen;
import net.minecraft.entity.boss.dragon.EnderDragonEntity;
import net.minecraft.item.Items;
import net.minecraft.resource.DataPackSettings;
import net.minecraft.server.integrated.IntegratedServer;
import net.minecraft.util.WorldSavePath;
import net.minecraft.util.registry.RegistryTracker;
import net.minecraft.world.*;
import net.minecraft.world.gen.GeneratorOptions;
import net.minecraft.world.level.LevelInfo;
import static java.nio.file.StandardOpenOption.*;
import static r3.Lab.fields;

/** Local, file-driven client/server rendezvous. No Lab session or skill is ever created here. */
public final class Tas {
    static final boolean ENABLED=Boolean.getBoolean("tas.enabled");
    public static volatile boolean emergency;
    private static Tas a;
    private enum Gate { FREE, ARM, WARM, IN_TRANSIT, IDLE, PERMIT, RUNNING }
    private static volatile Gate gate=Gate.FREE;
    public static boolean enabled() { return ENABLED; }
    public static boolean controlled() { return gate!=Gate.FREE; }
    public static boolean serverBegin(IntegratedServer server) {
        switch(gate) {
            case FREE: return FixedWorld.login(server);
            case ARM:
                if (FixedWorld.locked()) {
                    if(!FixedWorld.arm(server)) return false;
                    gate=a.warming>0 ? Gate.WARM : Gate.IDLE;
                } else {
                    if(FixedWorld.observing()) ServerTrace.sample(server,0);
                    gate=Gate.IDLE;
                }
                return false;
            case PERMIT:
                gate=Gate.RUNNING;
                if (FixedWorld.randomized()) FixedWorld.drain(server);
                return true;
            default: return false;
        }
    }
    public static void serverEnd(IntegratedServer server) {
        if(gate!=Gate.RUNNING) return;
        if(FixedWorld.randomized()) FixedWorld.drain(server);
        if(FixedWorld.observing()) ServerTrace.sample(server, a.warming>0 ? -a.warming+1 : a.t);
        if(FixedWorld.locked() && (a.warming>0 || FixedWorld.fenced())) {
            FixedWorld.finishServer(server,a.c,()->{
                if (a.closed) return;
                if (a.warming>0) a.warming--;
                gate=a.warming>0?Gate.WARM:Gate.IDLE;
            });
        } else gate=Gate.IDLE;
    }
    public static boolean begin(MinecraftClient c) {
        try {
            if(a==null) a=new Tas(c);
            return a.beginTick();
        } catch(Exception e) {
            if(a!=null) a.fail(e); else { e.printStackTrace(); c.scheduleStop(); }
            return false;
        }
    }
    public static void input() {
        if(a!=null && a.inTick && !a.submitted) try { a.submit(); } catch(Exception e) { a.fail(e); }
    }
    public static void end() {
        if(a!=null && a.warmTick && !a.closed) {
            a.warmTick=false;
            a.permit();
            return;
        }
        if(a==null || !a.inTick || a.closed) return;
        a.inTick=false;
        if(!a.submitted) { a.fail(new IllegalStateException("no_input_hook")); return; }
        a.t++;
        a.permit();
    }
    private void permit() {
        if(warming>0 || FixedWorld.fenced()) {
            gate=Gate.IN_TRANSIT;
            try { FixedWorld.finishClient(c,()->{if(!closed) gate=Gate.PERMIT;}); }
            catch(Exception e) { fail(e); }
        } else gate=Gate.PERMIT;
    }
    public static void frame() {
        if(a!=null && !a.closed) try { a.render(); } catch(Exception e) { a.fail(e); }
    }
    public static void lostFocus() {
        if(a!=null && !a.closed && controlled()) {
            a.io.release();
            a.event("focus_release");
            if(Boolean.getBoolean("tas.focusPause")) a.pauseRequested=true;
        }
    }

    private final MinecraftClient c;
    private final Path dir,save;
    private final TasIO io;
    private final Plan plan;
    private final PrintWriter states,inputs,events;
    private final Gson json=Lab.JSON;
    private final long epoch=System.nanoTime();
    private final TreeMap<Long,JsonObject> rows=new TreeMap<>();
    private boolean started,ready,inTick,submitted,closed,playing,pauseRequested,stopping,handedOff;
    private int warm,setup,settled,baseTick,warming;
    private boolean warmTick;
    private long t,limit,due,period,baseTime;
    private String waiting;
    private JsonObject until;
    private Recording video;
    // End poem is a pause screen. These are UI frames, never extra world ticks.
    private static final int POEM_FRAMES=600;
    private Recording poem;
    private long poemTick=-1;
    private boolean poemReady, poemClosed;
    public static float poemDelta() {
        return a!=null && a.poem!=null ? 1.0F : 0.0F;
    }
    public static boolean finishingPortalTick() {
        return FixedWorld.line() && (gate==Gate.IN_TRANSIT || gate==Gate.PERMIT || gate==Gate.RUNNING);
    }
    private TasMonitor monitor;
    // Only the renderer owns these four filter values. Never write the entity,
    // world, player speed, look input, tick counter or option slider.
    private boolean initializedView;
    private String lensSource="vanilla";
    private float viewDelta,previousFov,currentFov;
    private double worldFov;
    private Map<String,Object> recordedView;
    public static float[] startProjection() {
        if(a==null || a.closed || a.initializedView || gate!=Gate.IDLE || a.t!=0 || a.c.player==null) return null;
        a.initializedView=true;
        if(FixedWorld.BASE==0 || Boolean.getBoolean("tas.rawView")) return null;
        var p=a.c.player;
        float f=p.getSpeed(), y=p.getStandingEyeHeight();
        float[] init={f,f,y,y};
        a.lensSource="standing";
        if(System.getProperty("tas.lens")!=null) {
            String[] values=System.getProperty("tas.lens").split(",");
            if(values.length!=4) throw new IllegalArgumentException("lens_size");
            for(int i=0;i<4;i++) {
                float v=Float.parseFloat(values[i]);
                if(!(v>0 && v<=(i<2?1.5f:2.5f))) throw new IllegalArgumentException("lens_range");
                init[i]=v;
            }
            a.lensSource="checkpoint";
        }
        return init;
    }
    public static void projection(float delta,float previous,float current,double degrees) {
        if(a==null || a.closed) return;
        a.viewDelta=delta; a.previousFov=previous; a.currentFov=current; a.worldFov=degrees;
    }
    private void rememberView() {
        var cam=c.gameRenderer.getCamera();
        var y=(r3.mixin.LineCamera)cam;
        recordedView=fields("frame",t,"global",FixedWorld.BASE+t,"origin",lensSource,
            "pos",Observation.xyz(cam.getPos()),"yaw",cam.getYaw(),"pitch",cam.getPitch(),
            "eyePrev",y.r3PreviousEye(),"eye",y.r3Eye(),"eyeTarget",c.player.getStandingEyeHeight(),
            "fovPrev",previousFov,"fov",currentFov,"fovTarget",c.player.getSpeed(),
            "degrees",worldFov,"delta",viewDelta,"fovOption",c.options.fov);
    }
    private String alarm;
    private long checked=-1;
    private List<int[]> watch=new ArrayList<>();
    private long ms() { return (System.nanoTime()-epoch)/1000000; }
    private Tas(MinecraftClient client) throws Exception {
        c=client;
        dir=Paths.get(System.getProperty("r3.dir")).toRealPath();
        save=dir.resolve("instance/saves/R3Lab").toRealPath();
        if(!dir.getParent().endsWith("tas-step1") || !save.equals(dir.resolve("instance/saves/R3Lab"))
                || !dir.resolve("instance").equals(c.runDirectory.toPath().toRealPath())
                || !Files.readString(save.resolve("r3.marker")).equals(dir.getFileName().toString()))
            throw new IOException("not_trial");
        plan=json.fromJson(Files.readString(dir.resolve("plan.json")),Plan.class);
        plan.init();
        if(!fixture() && !plan.prepare.isEmpty()) throw new IOException("commands_on_main");
        states=log("states"); inputs=log("inputs"); events=log("events");
        io=new TasIO(c,plan);
        FixedWorld.open(dir);
        if(FixedWorld.line()) monitor=new TasMonitor(dir,io,FixedWorld.BASE);
        event("boot_"+System.getProperty("tas.source"));
    }
    private boolean fixture() { return "fixture".equals(System.getProperty("tas.source")); }
    private PrintWriter log(String name) throws IOException {
        return new PrintWriter(Files.newBufferedWriter(dir.resolve(name+".jsonl"),CREATE_NEW));
    }
    private void event(String name,Object... kv) {
        Map<String,Object> e=fields("event",name,"t",t,"ms",ms());
        e.putAll(fields(kv)); events.println(json.toJson(e)); events.flush();
    }
    private boolean local() throws IOException {
        return c.player!=null && c.world!=null && c.isIntegratedServerRunning() && !c.getServer().isRemote()
            && c.getNetworkHandler()!=null && c.getNetworkHandler().getConnection().isLocal()
            && c.getNetworkHandler().getConnection().isOpen()
            && c.getServer().getSavePath(WorldSavePath.ROOT).toRealPath().equals(save)
            && c.getServer().getSaveProperties().getGeneratorOptions().getSeed()==1764513580L;
    }
    private boolean setup() throws Exception {
        if(!started && c.currentScreen instanceof TitleScreen && c.getOverlay()==null && ++warm>=4) {
            started=true;
            if("natural".equals(System.getProperty("tas.source"))) {
                if(Files.exists(save.resolve("level.dat"))) throw new IOException("existing_level");
                LevelInfo level=new LevelInfo("R3Lab",GameMode.SURVIVAL,false,Difficulty.PEACEFUL,false,
                    new GameRules(),DataPackSettings.SAFE_MODE);
                GeneratorOptions options=GeneratorOptions.getDefaultOptions().withHardcore(false,OptionalLong.of(1764513580L));
                c.method_29607("R3Lab",level,RegistryTracker.create(),options);
            } else c.startIntegratedServer("R3Lab");
        }
        if(!started || c.world==null || c.player==null || c.interactionManager==null) return true;
        if(!local()) throw new IOException("world_guard");
        if(c.currentScreen instanceof GameMenuScreen) c.openScreen(null);
        if(c.currentScreen!=null || c.getOverlay()!=null || c.isPaused()) return true;
        if(setup<plan.prepare.size()) {
            if(++warm%3==0) {
                String cmd=plan.prepare.get(setup++);
                event("fixture_only","command",cmd);
                c.player.sendChatMessage(cmd);
            }
            return true;
        }
        if(c.interactionManager.getCurrentGameMode()!=GameMode.SURVIVAL ||
            (fixture() && (!c.player.isOnGround() || c.player.getPos().distanceTo(Plan.vec(plan.start))>0.06
            || !c.world.getRegistryKey().getValue().toString().equals(plan.dimension)))) {
            settled=0; return true;
        }
        if(++settled<plan.settleTicks) return true;
        if (FixedWorld.locked()) {
            if(!FixedWorld.clientReady(c)) return false;
            warming=FixedWorld.warmup();
        }
        io.clear();
        gate=Gate.ARM;
        return false;
    }
    private boolean beginTick() throws Exception {
        if(closed) return false;
        if (FixedWorld.locked() && !ready && ms()>120000)
            throw new IOException("fixed_setup_timeout_"+gate+"_"+warming+"_"+c.currentScreen+"_"+FixedWorld.status);
        if(!controlled()) return setup();
        if(gate==Gate.WARM) {
            if (!local() || c.isPaused() || c.currentScreen!=null) throw new IOException("warmup_interrupted");
            io.clear();
            warmTick=true;
            return true;
        }
        if(!ready || video.count<=t || !playing || stopping || pauseRequested || gate!=Gate.IDLE || t>=limit || ms()<due) return false;
        if(FixedWorld.line() && c.currentScreen instanceof CreditsScreen) return false;
        if(!local() || c.interactionManager.getCurrentGameMode()!=GameMode.SURVIVAL || !c.player.isAlive())
            throw new IOException("singleplayer_survival_guard");
        if(c.currentScreen!=null && !(c.currentScreen instanceof HandledScreen)
                && !(c.currentScreen instanceof DownloadingTerrainScreen)) throw new IOException("unexpected_screen_"+c.currentScreen);
        if(c.isPaused() && !(c.currentScreen instanceof DownloadingTerrainScreen)) throw new IOException("vanilla_paused");
        inTick=true; submitted=false;
        due=Math.max(due+period,ms());
        if(c.currentScreen!=null || c.getOverlay()!=null) submit();
        return true;
    }
    private Map<String,Object> sample() {
        Map<String,Object> s=io.sample();
        IntegratedServer server=c.getServer();
        s.putAll(fields("t",t,"ms",ms(),"serverTick",server.getTicks(),"serverTime",server.getOverworld().getTime(),
                "difficulty",server.getSaveProperties().getDifficulty().name(),"framesRecorded",video==null?0:video.count));
        if(FixedWorld.line()) {
            s.put("global",FixedWorld.BASE+t);
            if(recordedView!=null) s.put("camera",recordedView);
            s.put("playing",playing);
            if(poemTick>=0) {
                s.put("creditsTick",poemTick);
                s.put("creditsFrames",poemReady ? POEM_FRAMES : poem==null ? 0 : poem.count);
                s.put("creditsReady",poemReady);
                s.put("creditsClosed",poemClosed);
            }
            if(alarm!=null) s.put("alarm",alarm);
            // Vanilla may not send the health packet until the first real tick after login.
            // Read the persisted player during the idle gate, without simulating a tick.
            if(gate==Gate.IDLE) {
                var p=FixedWorld.player(server);
                s.put("serverFeet",Observation.xyz(p.getPos()));
                s.put("serverHealth",p.getHealth());
                s.put("serverFood",p.getHungerManager().getFoodLevel());
                s.put("serverGround",p.isOnGround());
                s.put("serverSelected",p.inventory.selectedSlot);
                s.put("serverDimension",p.world.getRegistryKey().getValue().toString());
                List<Object> inv=new ArrayList<>();
                for(int i=0;i<p.inventory.size();i++) {
                    var st=p.inventory.getStack(i);
                    if(!st.isEmpty()) inv.add(new Object[]{i,Observation.item(st),st.getCount(),st.getDamage()});
                }
                s.put("serverInv",inv);
                if(c.world!=null && c.world.getRegistryKey()==World.END && p.world.getRegistryKey()==World.END)
                    sampleEnd(s,p.getServerWorld());
            }
        }
        if(!watch.isEmpty()) {
            ArrayList<Object> blocks=new ArrayList<>();
            for(int[] p:watch) blocks.add(new Object[]{p,c.world.getBlockState(Plan.block(p)).toString()});
            s.put("watch",blocks);
        }
        return s;
    }
    // Only called by line mode at IDLE, after both sides have entered the End.
    // Read existing entities, including the death animation. No chunk or path queries.
    private void sampleEnd(Map<String,Object> s,net.minecraft.server.world.ServerWorld world) {
        var fight=world.getEnderDragonFight();
        if(fight!=null) {
            s.put("dragonKilled",fight.hasPreviouslyKilled());
            s.put("crystals",fight.getAliveEndCrystals());
        }
        for(var e:world.iterateEntities()) {
            if(e.removed || !(e instanceof EnderDragonEntity)) continue;
            var d=(EnderDragonEntity)e;
            var phase=d.getPhaseManager().getCurrent();
            var head=d.partHead;
            s.put("dragonPhase",phase.getType().getTypeId());
            Map<String,Object> data=fields("id",d.getEntityId(),"phase",phase.getType().toString(),
                    "health",d.getHealth(),"hurtTime",d.hurtTime,"regen",d.timeUntilRegen,
                    "deathTicks",d.ticksSinceDeath,"healing",d.connectedCrystal!=null,
                    "body",Observation.xyz(d.getPos()),"velocity",Observation.xyz(d.getVelocity()),"yaw",d.yaw,
                    "head",Observation.xyz(head.getPos()),"headCenter",Observation.xyz(head.getBoundingBox().getCenter()),
                    "headDelta",new double[]{head.getX()-head.prevX,head.getY()-head.prevY,head.getZ()-head.prevZ});
            var target=phase.getTarget();
            if(target!=null) data.put("target",Observation.xyz(target));
            var localDragon=c.world.getEntityById(d.getEntityId());
            if(localDragon instanceof EnderDragonEntity) {
                var part=((EnderDragonEntity)localDragon).partHead;
                data.put("clientHead",Observation.xyz(part.getBoundingBox().getCenter()));
            }
            s.put("dragon",data);
            return;
        }
    }
    private void submit() throws Exception {
        submitted=true;
        Map<String,Object> s=sample();
        states.println(json.toJson(s));
        JsonObject cmd=rows.remove(t);
        if(cmd==null) cmd=new JsonObject();
        cmd.addProperty("t",t);
        if(cmd.has("handoff")) {
            if(FixedWorld.line()) throw new IOException("line_forbids_handoff");
            if(!"C37".equals(cmd.get("handoff").getAsString()) || cmd.entrySet().size()!=2)
                throw new IOException("handoff_requires_dedicated_C37_row");
            developmentHandoff(s);
        }
        io.submit(cmd);
        inputs.println(json.toJson(cmd));
        if(inputs.checkError() || states.checkError()) throw new IOException("log_write");
    }
    // Development only. The explicit, logged tape row is the sole trigger.
    // Use the integrated server's command source, with no player permission changes.
    private void developmentHandoff(Map<String,Object> before) throws Exception {
        if(handedOff || !local() || c.currentScreen!=null || !c.player.isOnGround()
                || !"minecraft:the_nether".equals(before.get("dimension"))
                || c.player.getPos().distanceTo(new net.minecraft.util.math.Vec3d(-164.5,82,58.5))>2)
            throw new IOException("not_C37_handoff");
        int obsidian=Observation.total(c.player,Items.OBSIDIAN);
        if(obsidian!=2 && obsidian!=5) throw new IOException("C37_unexpected_obsidian");
        List<String> commands=new ArrayList<>(List.of(
            "give @s minecraft:ender_pearl 13","give @s minecraft:blaze_powder 12"));
        // Natural C04 yields two. The earlier development fixture already has five.
        // C37 itself must still provide the other five through ordinary chest clicks.
        if(obsidian==2) commands.add("give @s minecraft:obsidian 3");
        IntegratedServer server=c.getServer();
        UUID id=c.player.getUuid();
        handedOff=true;
        Map<String,Object> record=fields("t",t,"before",before,"commands",commands,"obsidianBefore",obsidian,
            "reason","Development only. Excluded blaze encounters and piglin barter.");
        write("development-handoff.json",record);
        event("development_handoff", "details",record);
        server.submit(()->{
            var player=server.getPlayerManager().getPlayer(id);
            if(player==null || player.world.getRegistryKey()!=World.NETHER
                    || player.getPos().distanceTo(new net.minecraft.util.math.Vec3d(-164.5,82,58.5))>2
                    || player.world.getBlockState(new net.minecraft.util.math.BlockPos(-165,82,59)).getBlock()
                        !=net.minecraft.block.Blocks.CHEST
                    || player.inventory.main.stream().filter(item->item.isEmpty()).count()<2
                    || countInInventory(player.inventory,Items.OBSIDIAN)!=obsidian
                    || countInInventory(player.inventory,Items.ENDER_PEARL)!=0
                    || countInInventory(player.inventory,Items.BLAZE_POWDER)!=0)
                throw new IllegalStateException("C37_server_guard");
            var source=server.getCommandSource().withEntity(player).withSilent();
            for(String command:commands)
                if(server.getCommandManager().execute(source,command)!=1)
                    throw new IllegalStateException("C37_give_failed");
            if(countInInventory(player.inventory,Items.OBSIDIAN)!=5
                    || countInInventory(player.inventory,Items.ENDER_PEARL)!=13
                    || countInInventory(player.inventory,Items.BLAZE_POWDER)!=12)
                throw new IllegalStateException("C37_supply_totals");
        }).get();
        event("development_handoff_complete");
    }
    private static int countInInventory(net.minecraft.entity.player.PlayerInventory inventory,
                                        net.minecraft.item.Item type) {
        int count=0;
        for(int i=0;i<inventory.size();i++) {
            var stack=inventory.getStack(i);
            if(stack.getItem()==type) count+=stack.getCount();
        }
        return count;
    }
    private void write(String name, Object data) throws IOException {
        Path tmp=dir.resolve(name+".tmp");
        Files.writeString(tmp,json.toJson(data));
        Files.move(tmp,dir.resolve(name),StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
    }
    private void reply(String id,Object data) throws IOException { write(id+".reply.json",data); }
    private boolean match() {
        if(until==null) return false;
        Map<String,Object> s=sample();
        for(Map.Entry<String,JsonElement> e:until.entrySet())
            if(!e.getValue().equals(json.toJsonTree(s.get(e.getKey())))) return false;
        return true;
    }
    private void request() throws Exception {
        Path file=dir.resolve("request.json");
        if(!Files.isRegularFile(file)) return;
        JsonObject q=json.fromJson(Files.readString(file),JsonObject.class);
        Files.delete(file);
        String id=q.get("id").getAsString();
        if(!id.matches("[a-z0-9]{1,40}")) throw new IOException("bad_request_id");
        String op=q.get("op").getAsString();
        event("request","q",q);
        try {
            if(FixedWorld.line() && c.currentScreen instanceof CreditsScreen &&
                    !Set.of("stop","status","pause","credits_close").contains(op))
                throw new IOException("credits_wait_then_close");
            switch(op) {
                case "stop": stopping=true; break;
                case "pause": pauseRequested=true; break;
                case "status": break;
                case "credits_close":
                    if(!FixedWorld.line() || playing || !poemReady || poemClosed || t!=poemTick ||
                       !(c.currentScreen instanceof CreditsScreen) || !local())
                        throw new IOException("not_completed_credits");
                    // Use the vanilla screen's Escape handler. Let its normal
                    // respawn exchange finish before accepting another request.
                    if(!c.currentScreen.keyPressed(org.lwjgl.glfw.GLFW.GLFW_KEY_ESCAPE,0,0))
                        throw new IOException("credits_esc_rejected");
                    poemClosed=true;
                    event("credits_escape","global",FixedWorld.BASE+t);
                    gate=Gate.IN_TRANSIT;
                    FixedWorld.finishClient(c,()->FixedWorld.finishServer(c.getServer(),c,()->{
                        if(!closed) gate=Gate.IDLE;
                    }));
                    reply(id,fields("accepted",true,"global",FixedWorld.BASE+t));
                    return;
                case "scan":
                    Map<String,Object> result=sample();
                    result.put("blocks",io.scan(q.get("x").getAsInt(),q.get("y").getAsInt(),q.get("z").getAsInt(),q.get("radius").getAsInt()));
                    reply(id,result); return;
                case "watch":
                    watch=Arrays.asList(json.fromJson(q.get("points"),int[][].class));
                    break;
                case "save":
                    if(playing) throw new IOException("not_paused");
                    IntegratedServer server=c.getServer();
                    server.submit(()->{
                        server.getPlayerManager().saveAllPlayerData();
                        boolean saved=server.save(false,true,false);
                        if(FixedWorld.line() && !saved) throw new IllegalStateException("save_failed");
                    }).get();
                    break;
                case "play":
                case "run":
                    if(playing) throw new IOException("busy");
                    long length=op.equals("run")?Long.MAX_VALUE-t:q.get("length").getAsLong();
                    if(length<1 || length>Long.MAX_VALUE-t) throw new IOException("bad_length");
                    rows.clear();
                    if(q.has("commands")) for(JsonElement e:q.getAsJsonArray("commands")) {
                        JsonObject row=e.getAsJsonObject();
                        if(FixedWorld.line() && row.has("handoff")) throw new IOException("line_forbids_handoff");
                        long i=row.get("t").getAsLong();
                        if(i<0 || i>=length || rows.put(t+i,row)!=null) throw new IOException("duplicate_or_bad_tick");
                    }
                    until=q.getAsJsonObject("until");
                    limit=t+length;
                    period=q.has("period")?Math.max(0,q.get("period").getAsLong()):op.equals("run")?50:0;
                    due=ms();
                    if(monitor!=null) { monitor.start(q); alarm=null; checked=-1; }
                    playing=true;
                    if(op.equals("play")) waiting=id;
                    inspectNext();
                    if(op.equals("play")) return;
                    break;
                case "clear":
                    if(playing) throw new IOException("busy");
                    io.clear(); break;
                default: throw new IOException("bad_op");
            }
            reply(id,sample());
        } catch(Exception e) { reply(id,fields("error",e.toString())); }
    }
    private void inspectNext() throws IOException {
        if(monitor==null || !playing || checked==t || pauseRequested) return;
        checked=t;
        alarm=monitor.check(sample(),rows.get(t));
        if(alarm!=null) {
            event("alarm","reason",alarm,"global",t+FixedWorld.BASE);
            pauseRequested=true;
        }
    }
    private void recordPoem() throws IOException {
        if(poemReady) return;
        if(poemTick<0) {
            var player=FixedWorld.player(c.getServer());
            var fight=player.getServerWorld().getEnderDragonFight();
            if(!local() || c.world.getRegistryKey()!=World.END || player.world.getRegistryKey()!=World.END ||
                    !player.notInAnyWorld || fight==null || !fight.hasPreviouslyKilled())
                throw new IOException("unverified_credits_screen");
            pauseRequested=true;
            rows.clear();
            io.clear();
            poemTick=t;
            event("credits_begin","global",FixedWorld.BASE+t,"state",sample());
            poem=new Recording(Files.createDirectory(dir.resolve("credits")),c.getWindow());
            // Frame at UI time zero already belongs to the main recording.
            return;
        }
        if(poemTick!=t) throw new IOException("credits_clock_changed");
        poem.capture(c.getWindow(),(poem.count+1L)*50L,t);
        if(poem.count==POEM_FRAMES) {
            closePoem();
            poemReady=true;
            Map<String,Object> record=fields("run",dir.getFileName().toString(),"local",t,
                "global",FixedWorld.BASE+t,"frames",POEM_FRAMES,"fps",20,"state",sample(),
                "video","credits/window.mp4","index","credits/frames.csv");
            write("credits.json",record);
            event("credits_complete","global",FixedWorld.BASE+t,"frames",POEM_FRAMES);
        }
    }
    private void closePoem() throws IOException {
        Recording active=poem;
        poem=null;
        if(active!=null) active.close();
    }
    private void render() throws Exception {
        if(emergency || Files.exists(dir.resolve("STOP"))) { finish("emergency"); return; }
        if(gate!=Gate.IDLE) return;
        if(!ready) {
            // ARM may finish between drawing the loading screen and swapBuffers.
            // Require a world projection made under the idle gate. The input
            // clock stays at zero until that first real scene is available.
            if(FixedWorld.line() && (!initializedView || viewDelta!=1.0F)) return;
            baseTick=c.getServer().getTicks(); baseTime=c.getServer().getOverworld().getTime();
            FixedWorld.check(c,baseTick,baseTime);
            video=new Recording(dir,c.getWindow());
            ready=true;
            event("ready","state",sample());
        }
        if(c.getServer().getTicks()!=baseTick+t || c.getServer().getOverworld().getTime()!=baseTime+t)
            throw new IOException("clock_mismatch_at_"+t);
        if(video.count<=t) {
            if(FixedWorld.line()) rememberView();
            video.capture(c.getWindow(),50*t,t);
            if(t==0) write("ready.json",sample());
        }
        if(FixedWorld.line() && c.currentScreen instanceof CreditsScreen) recordPoem();
        inspectNext();
        if(playing && (pauseRequested || t>=limit || match())) {
            playing=false;
            io.release();
            event("paused","interrupted",pauseRequested,"matched",match());
            if(waiting!=null) { reply(waiting,sample()); waiting=null; }
        }
        pauseRequested=false;
        request();
        if(stopping) finish("stop");
    }
    private void fail(Exception e) { e.printStackTrace(); finish("error_"+e); }
    private void finish(String reason) {
        if(closed) return;
        closed=true; inTick=false;
        io.clear();
        try { closePoem(); } catch(IOException e) { e.printStackTrace(); }
        try {
            if(video!=null) video.close();
            Map<String,Object> result=fields("reason",reason,"ticks",t,"released",true,"ms",ms());
            if(ready && c.player!=null && c.world!=null && c.getServer()!=null) result.put("state",sample());
            event("finish","result",result);
            states.close(); inputs.close(); events.close();
            write("result.json",result);
        } catch(Exception e) { e.printStackTrace(); }
        // Disconnection is processed by the integrated server connection tick.
        // Release the gate after the last observation and before vanilla tears down the world.
        FixedWorld.close();
        gate=Gate.FREE;
        c.scheduleStop();
    }
}

