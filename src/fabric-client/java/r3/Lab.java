package r3;

import com.google.gson.Gson;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.gui.screen.TitleScreen;
import net.minecraft.client.gui.screen.GameMenuScreen;
import net.minecraft.client.gui.screen.DownloadingTerrainScreen;
import net.minecraft.client.gui.screen.ingame.GenericContainerScreen;
import net.minecraft.client.gui.screen.ingame.InventoryScreen;
import net.minecraft.item.Items;
import net.minecraft.util.WorldSavePath;
import net.minecraft.world.GameMode;
import org.lwjgl.glfw.GLFW;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import static java.nio.file.StandardOpenOption.*;
import static r3.Observation.xyz;

/** A single-use lab session. An unconfigured instance never starts a controller. */
public final class Lab {
    static final Gson JSON = new Gson();
    static Lab active;
    static boolean booted;
    final MinecraftClient c;
    final Path dir, save;
    final Plan plan;
    final Controls controls;
    private final long epoch = System.nanoTime();
    long tick, firstTick, firstMs, finishedMs, lastTickMs;
    private long inputTick = -1;
    private int setup, settled, title;
    private boolean initialPauseCleared;
    boolean joining, prepared, measuring, done, closing;
    Recording recording;
    final PrintWriter log, states;
    private Controller controller;
    String destination, currentDimension;
    boolean awaitingChest, crafting;
    private boolean expectedUI() {
        return (awaitingChest && c.currentScreen instanceof GenericContainerScreen)
                || (crafting && c.currentScreen instanceof InventoryScreen);
    }

    static Map<String,Object> fields(Object... kv) {
        Map<String,Object> m=new LinkedHashMap<>();
        for(int i=0;i<kv.length;i+=2) m.put((String)kv[i],kv[i+1]);
        return m;
    }
    long ms() { return (System.nanoTime()-epoch)/1000000; }
    int elapsed() { return (int)(tick-firstTick); }
    void event(String name,Object... kv) {
        Map<String,Object> m=fields("event",name,"tick",tick,"ms",ms());
        m.putAll(fields(kv));
        log.println(JSON.toJson(m));
        if(log.checkError()) throw new IllegalStateException("events_write_failed");
    }
    private Lab(MinecraftClient c,Path folder) throws IOException {
        this.c=c;
        dir=folder.toRealPath();
        plan=JSON.fromJson(Files.readString(dir.resolve("plan.json")),Plan.class);
        plan.init();
        currentDimension=plan.dimension;
        save=dir.resolve("instance/saves/R3Lab").toRealPath();
        if(!dir.getParent().endsWith("r3-stage15") || !c.runDirectory.toPath().toRealPath().equals(dir.resolve("instance"))
                || !save.equals(dir.resolve("instance/saves/R3Lab"))
                || !Files.readString(save.resolve("r3.marker")).equals(dir.getFileName().toString()))
            throw new IOException("not_a_trial_copy");
        log=new PrintWriter(Files.newBufferedWriter(dir.resolve("events.jsonl"),CREATE_NEW));
        states=new PrintWriter(Files.newBufferedWriter(dir.resolve("states.jsonl"),CREATE_NEW));
        controls=new Controls(this);
        event("boot","world",plan.world,"task",plan.task,"side",plan.side,"mode",plan.mode);
    }

    public static void tick(MinecraftClient client) {
        if(!booted) {
            booted=true;
            String property=System.getProperty("r3.dir");
            if(property==null) return;
            try { active=new Lab(client,Paths.get(property)); }
            catch(Exception e) { e.printStackTrace(); client.scheduleStop(); return; }
        }
        if(active!=null) try { active.beforeTick(); } catch(Exception e) { active.abort(e); }
    }
    public static void input() {
        if(active!=null) try { active.onInput(); } catch(Exception e) { active.abort(e); }
    }
    public static void lostFocus() {
        if(active!=null && active.prepared && !active.done) {
            active.event("lost_focus");
            active.finish(false,"focus_lost");
        }
    }
    public static void render() {
        if(active==null || active.closing) return;
        Lab a=active;
        try {
            if(a.recording!=null) a.recording.capture(a.c.getWindow(),a.ms(),a.tick);
            if(a.done && a.ms()-a.finishedMs>=1300) a.close();
            if(!a.done && a.prepared && a.emergency()) a.finish(false,"emergency_stop");
        } catch(Exception e) { a.abort(e); a.close(); }
    }
    private boolean emergency() {
        return Files.exists(dir.resolve("STOP"))
            || GLFW.glfwGetKey(c.getWindow().getHandle(),GLFW.GLFW_KEY_F8)==GLFW.GLFW_PRESS;
    }
    private boolean local() throws IOException {
        return c.isIntegratedServerRunning() && !c.getServer().isRemote() && c.getNetworkHandler()!=null
            && c.getNetworkHandler().getConnection().isLocal() && c.getNetworkHandler().getConnection().isOpen()
            && c.getServer().getSavePath(WorldSavePath.ROOT).toRealPath().equals(save)
            && c.getServer().getSaveProperties().getGeneratorOptions().getSeed()==1764513580L;
    }
    boolean dimension(String expected) { return c.world.getRegistryKey().getValue().toString().equals(expected); }

    private void beforeTick() throws Exception {
        tick++;
        if(done) return;
        long now=ms();
        if(emergency()) { finish(false,"emergency_stop"); return; }
        if(!prepared && now>95000) { finish(false,"setup_timeout"); return; }
        if(!joining) {
            if(c.currentScreen instanceof TitleScreen && c.getOverlay()==null && ++title>=5) {
                joining=true;
                event("open_copy");
                c.startIntegratedServer(plan.world);
            }
            return;
        }
        if(c.world==null || c.player==null || c.interactionManager==null) {
            if(prepared) finish(false,"disconnected");
            return;
        }
        if(!local()) { finish(false,"world_guard"); return; }
        if(!prepared) {
            // A cold launch may open the pause screen before the first world render.
            // Only dismiss that first menu, before any fixture command or control.
            if(setup==0 && !initialPauseCleared && c.isWindowFocused() && c.currentScreen instanceof GameMenuScreen) {
                initialPauseCleared=true;
                event("initial_pause");
                c.openScreen(null);
                return;
            }
            if(c.currentScreen!=null || c.getOverlay()!=null || c.isPaused() || !c.isWindowFocused()) return;
            if(setup<plan.prepare.size()) {
                if(tick%3==0) {
                    String command=plan.prepare.get(setup++);
                    event("prepare","command",command);
                    c.player.sendChatMessage(command);
                }
                return;
            }
            if(!dimension(plan.dimension) || c.interactionManager.getCurrentGameMode()!=GameMode.SURVIVAL
                    || !c.player.isOnGround() || c.player.getPos().distanceTo(Plan.vec(plan.start))>0.06
                    || Observation.total(c.player,Items.ENDER_PEARL)!=plan.initialPearls
                    || Observation.total(c.player,Items.ENDER_EYE)!=plan.initialEyes) { settled=0; return; }
            if(++settled<plan.settleTicks) return;
            recording=new Recording(dir,c.getWindow());
            prepared=true;
            event("ready","feet",xyz(c.player.getPos()),"dimension",plan.dimension);
        } else if(now-lastTickMs>(destination==null?3000:10000)) { finish(false,"tick_timeout"); return; }
        lastTickMs=now;
        if(!c.isWindowFocused()) finish(false,"focus_lost");
        else if(c.isPaused() && destination!=null && (c.currentScreen==null
                || c.currentScreen instanceof DownloadingTerrainScreen)) {
            controls.release();
            if(elapsed()>plan.maxTicks) finish(false,"loading_timeout");
            return;
        }
        else if(c.isPaused()) finish(false,"paused");
        else if((c.currentScreen!=null && !expectedUI() && !(destination!=null && c.currentScreen instanceof DownloadingTerrainScreen))
                || c.getOverlay()!=null) finish(false,"unexpected_menu");
        else if(!c.player.isAlive()) finish(false,"dead");
        else if(c.interactionManager.getCurrentGameMode()!=GameMode.SURVIVAL) finish(false,"wrong_mode");
        else if(!dimension(currentDimension) && (destination==null || !dimension(destination))) finish(false,"wrong_dimension");
        else if(measuring && (elapsed()>plan.maxTicks || ms()-firstMs>plan.maxTicks*100L+2000))
            finish(false,"skill_timeout");
        else if(expectedUI()) onInput();
    }
    private void onInput() throws Exception {
        if(!prepared || closing || inputTick==tick || c.world==null || c.player==null || c.interactionManager==null) return;
        inputTick=tick;
        Observation.Ring ring=new Observation.Ring(c,plan);
        Map<String,Object> s=Observation.sample(c,plan,ring);
        s.put("tick",tick); s.put("ms",ms()); s.put("phase",done?"post":measuring?"measure":"observe");
        states.println(JSON.toJson(s));
        if(states.checkError()) throw new IOException("state_write_failed");
        if(done || recording.count<16 || (destination!=null && c.isPaused())) return;
        if((c.currentScreen!=null && !expectedUI()) || !c.isWindowFocused() || c.isPaused() || !local() || emergency()) {
            finish(false,"input_interlock"); return;
        }
        if(!measuring) {
            firstTick=tick; firstMs=ms(); measuring=true;
            event("start","feet",xyz(c.player.getPos()),"frames",ring.frames,"mask",ring.mask,"portal",ring.portal,
                    "eyes",Observation.total(c.player,Items.ENDER_EYE),"gameMode",c.interactionManager.getCurrentGameMode().name());
            controller=new Controller(this,(i,prior,observed)->i<plan.skills.size()?plan.skills.get(i):null);
        }
        controller.step(ring,s);
    }
    void finish(boolean success,String reason) {
        if(done) return;
        done=true;
        finishedMs=ms();
        if(controller!=null) controller.abort(reason);
        controls.release();
        Map<String,Object> r=fields("success",success,"reason",reason,"tick",tick,"endMs",finishedMs,
                "startMs",firstMs,"durationMs",measuring?finishedMs-firstMs:0,"ticks",measuring?elapsed():0,
                "released",controls.released(),"screen",c.currentScreen==null?"":c.currentScreen.getClass().getSimpleName(),
                "focused",!reason.equals("focus_lost") && c.isWindowFocused());
        if(c.player!=null) r.put("feet",xyz(c.player.getPos()));
        r.put("mode",plan.mode);
        try {
            Files.writeString(dir.resolve("result.json"),JSON.toJson(r),CREATE_NEW);
            event("finish","result",r);
        } catch(Exception e) { e.printStackTrace(); }
    }
    private void abort(Exception e) {
        e.printStackTrace();
        finish(false,"exception_"+e.getClass().getSimpleName()+"_"+e.getMessage());
    }
    private void close() {
        if(closing) return;
        closing=true;
        try {
            if(recording!=null) recording.close();
            states.close(); log.close();
        } catch(Exception e) { e.printStackTrace(); }
        c.scheduleStop();
    }
}
