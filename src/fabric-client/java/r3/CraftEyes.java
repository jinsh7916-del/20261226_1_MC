package r3;

import net.minecraft.client.gui.screen.ingame.InventoryScreen;
import net.minecraft.client.network.ClientPlayerEntity;
import net.minecraft.item.*;
import net.minecraft.screen.PlayerScreenHandler;
import net.minecraft.screen.slot.SlotActionType;
import static r3.Observation.*;

/** Fill a 2x2 grid from any number of stacks. Right clicks leave excess in the source. */
final class CraftEyes implements Skill {
    private final Session lab;
    private int needed, source=-1, delay, grid=1;
    private boolean made;
    CraftEyes(Session lab) { this.lab=lab; }
    private void click(PlayerScreenHandler h,int slot,int button,SlotActionType action) {
        lab.event("craft_click","slot",slot,"button",button,"action",action,"item",item(h.getSlot(slot).getStack()));
        lab.c.interactionManager.clickSlot(h.syncId,slot,button,action,lab.c.player);
        delay=2;
    }
    public void step(Ring r) {
        ClientPlayerEntity p=lab.c.player;
        if(lab.elapsed()==0) {
            needed=Math.max(0,12-r.filled-lab.before(Items.ENDER_EYE));
            if(needed==0) { lab.complete(true,"already_supplied"); return; }
            if(Math.min(lab.before(Items.ENDER_PEARL),lab.before(Items.BLAZE_POWDER))<needed
                    || !p.inventory.getCursorStack().isEmpty()) {
                lab.complete(false,"craft_baseline"); return;
            }
            lab.event("recipe","needed",needed,"pearls",lab.before(Items.ENDER_PEARL),
                    "powder",lab.before(Items.BLAZE_POWDER),"eyes",lab.before(Items.ENDER_EYE));
            lab.host.crafting=true; lab.controls.tap(lab.c.options.keyInventory);
            delay=3; return;
        }
        if(lab.elapsed()>230) { lab.complete(false,"craft_timeout"); return; }
        if(--delay>0) return;
        if(!(lab.c.currentScreen instanceof InventoryScreen) || p.currentScreenHandler!=p.playerScreenHandler) {
            lab.complete(false,"unexpected_inventory_close"); return;
        }
        PlayerScreenHandler h=p.playerScreenHandler;
        ItemStack cursor=p.inventory.getCursorStack();
        if(made) {
            if(h.getSlot(0).getStack().isEmpty() && h.getSlot(1).getStack().isEmpty()
                && h.getSlot(2).getStack().isEmpty() && cursor.isEmpty()
                && total(p,Items.ENDER_EYE)==lab.before(Items.ENDER_EYE)+needed
                && total(p,Items.BLAZE_POWDER)==lab.before(Items.BLAZE_POWDER)-needed
                && total(p,Items.ENDER_PEARL)==lab.before(Items.ENDER_PEARL)-needed) {
                lab.event("crafted","eyes",total(p,Items.ENDER_EYE),"pearls",total(p,Items.ENDER_PEARL),
                          "powder",total(p,Items.BLAZE_POWDER),"made",needed);
                p.closeHandledScreen(); lab.host.crafting=false;
                lab.complete(true,"crafted");
            }
            return;
        }
        if(grid<=2) {
            Item ingredient=grid==1?Items.ENDER_PEARL:Items.BLAZE_POWDER;
            ItemStack placed=h.getSlot(grid).getStack();
            int left=needed-placed.getCount();
            if(left<0 || (!placed.isEmpty() && placed.getItem()!=ingredient)
                   || (!cursor.isEmpty() && (source<0 || cursor.getItem()!=ingredient))) {
                lab.complete(false,"craft_grid_changed"); return;
            }
            if(!cursor.isEmpty()) {
                click(h,left==0?source:grid,left>0 && cursor.getCount()>left?1:0,SlotActionType.PICKUP); return;
            }
            if(left==0) { grid++; source=-1; return; }
            for(int i=9;i<=44;i++) if(h.getSlot(i).getStack().getItem()==ingredient) {
                source=i; click(h,i,0,SlotActionType.PICKUP); return;
            }
            lab.complete(false,"ingredient_changed"); return;
        }
        if(cursor.isEmpty() && h.getSlot(0).getStack().getItem()==Items.ENDER_EYE) {
            click(h,0,0,SlotActionType.QUICK_MOVE); made=true; delay=7;
        }
    }
}
