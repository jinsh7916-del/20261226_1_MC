package r3;

import java.util.*;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.gui.screen.ingame.InventoryScreen;
import net.minecraft.item.*;
import net.minecraft.screen.slot.SlotActionType;
import static r3.Observation.*;

/** Each invocation has its own clock, starting pose, inventory and one result. */
final class Session {
    final MinecraftClient c;
    final Controls controls;
    final Plan plan;
    final Lab host;
    final long firstTick;
    final double[] start;
    final String name;
    final Map<Item,Integer> initial=new HashMap<>();
    long tick;
    String reason;
    boolean success;
    private int source=-1, dest;
    private long swapAt;

    Session(Lab lab,String name) {
        host=lab; c=lab.c; controls=lab.controls; plan=lab.plan; this.name=name;
        firstTick=tick=lab.tick;
        start=xyz(c.player.getPos());
        for(int i=0;i<c.player.inventory.size();i++) {
            ItemStack s=c.player.inventory.getStack(i);
            initial.merge(s.getItem(),s.getCount(),Integer::sum);
        }
    }
    int before(Item item) { return initial.getOrDefault(item,0); }
    int elapsed() { return (int)(tick-firstTick); }
    void event(String key,Object... args) { host.event(key,args); }
    boolean dimension(String key) { return host.dimension(key); }
    void complete(boolean ok,String why) {
        if(reason!=null) throw new IllegalStateException("duplicate_result");
        success=ok; reason=why;
    }

    /** Prefer a matching hand, then a hotbar key, then a vanilla number-key inventory swap. */
    boolean equip(Item item) {
        if(source>=0) {
            if(tick-swapAt>14) { complete(false,"swap_timeout"); return false; }
            if(!(c.currentScreen instanceof InventoryScreen)) return false;
            if(c.player.currentScreenHandler!=c.player.playerScreenHandler || !c.player.inventory.getCursorStack().isEmpty()) {
                complete(false,"swap_guard"); return false;
            }
            if(c.player.inventory.getStack(dest).getItem()==item) {
                c.player.closeHandledScreen(); host.crafting=false; source=-1; return false;
            }
            if(c.player.inventory.getStack(source).getItem()!=item) { complete(false,"swap_changed"); return false; }
            event("swap","from",source,"to",dest,"item",item(c.player.inventory.getStack(source)));
            c.interactionManager.clickSlot(c.player.playerScreenHandler.syncId,source,dest,SlotActionType.SWAP,c.player);
            return false;
        }
        if(c.player.getMainHandStack().getItem()==item) return true;
        for(int i=0;i<36;i++) if(c.player.inventory.getStack(i).getItem()==item) {
            if(i<9) controls.select(i);
            else {
                source=i; dest=c.player.inventory.selectedSlot; swapAt=tick;
                host.crafting=true; controls.tap(c.options.keyInventory);
            }
            return false;
        }
        complete(false,"missing_"+item.toString()); return false;
    }
}
