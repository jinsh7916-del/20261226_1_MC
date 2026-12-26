package r3;

import net.minecraft.client.network.ClientPlayerEntity;
import net.minecraft.entity.*;
import net.minecraft.item.Items;
import net.minecraft.util.hit.*;
import static r3.Observation.*;

/** Target a single adult in the practice bay. Check cooldown, damage, gold and item entities. */
final class EntitySkill implements Skill {
    final Session lab;
    final boolean trade;
    LivingEntity target;
    long sent=-1;
    float health;
    boolean accepted;
    int strikes, baseline;
    java.util.Set<Integer> known=new java.util.HashSet<>();
    ItemEntity reward;
    net.minecraft.item.ItemStack received;
    EntitySkill(Session l) { lab=l; trade=l.name.equals("barter"); }
    public void step(Ring ring) {
        ClientPlayerEntity p=lab.c.player;
        if(sent<0 && !lab.equip(trade?Items.GOLD_INGOT:Items.IRON_AXE)) return;
        if(target==null) {
            for(Entity e:lab.c.world.getEntities(p,p.getBoundingBox().expand(3))) {
                if(type(e).equals(trade?"piglin":"zombie") && e instanceof LivingEntity && !((LivingEntity)e).isBaby()) {
                    if(target!=null) { lab.complete(false,"ambiguous_mob"); return; }
                    target=(LivingEntity)e;
                }
            }
            if(target==null) { lab.complete(false,"missing_mob"); return; }
            lab.event("target","id",target.getEntityId(),"type",type(target),"health",target.getHealth());
        }
        if(sent>=0) {
            if(trade) {
                if(!accepted && total(p,Items.GOLD_INGOT)==lab.before(Items.GOLD_INGOT)-1 && target.getOffHandStack().getItem()==Items.GOLD_INGOT) {
                    lab.event("gold_accepted","id",target.getEntityId());
                    accepted=true;
                }
                if(reward==null) {
                    for(Entity e:lab.c.world.getEntities(p,p.getBoundingBox().expand(12))) if(e instanceof ItemEntity && known.add(e.getEntityId())
                            && accepted && lab.tick-sent>=100 && e.distanceTo(target)<2.3) {
                        if(reward!=null) { lab.complete(false,"ambiguous_drop"); return; }
                        reward=(ItemEntity)e; received=reward.getStack().copy();
                        baseline=total(p,received.getItem());
                        lab.event("barter_drop","id",e.getEntityId(),"item",item(received),"count",received.getCount(),
                                  "feet",xyz(e.getPos()),"ticks",lab.tick-sent);
                    }
                } else if(lab.c.world.getEntityById(reward.getEntityId())==null
                        && total(p,received.getItem())==baseline+received.getCount()) {
                    lab.event("pickup","id",reward.getEntityId(),"item",item(received),"count",received.getCount());
                    lab.complete(true,"barter_picked_up"); return;
                }
                if(lab.tick-sent>200) lab.complete(false,"barter_timeout");
                return;
            }
            if(target.getHealth()<health) {
                lab.event("damage","strike",strikes,"before",health,"after",target.getHealth());
                if(target.getHealth()<=0) { lab.complete(true,"zombie_defeated"); return; }
                sent=-1;
            } else if(lab.tick-sent>20) { lab.complete(false,"attack_unconfirmed"); return; }
            else return;
        }
        if(!target.isAlive() || p.distanceTo(target)>3 || p.getHealth()<10) { lab.complete(false,"combat_guard"); return; }
        HitResult ray=lab.c.crosshairTarget;
        if(ray==null || ray.getType()!=HitResult.Type.ENTITY || ((EntityHitResult)ray).getEntity()!=target) {
            lab.controls.aim(target.getPos().add(0,1.4,0)); return;
        }
        if(p.getMainHandStack().getItem()!=(trade?Items.GOLD_INGOT:Items.IRON_AXE)) {
            lab.complete(false,"wrong_equipment"); return;
        }
        if(!trade && p.getAttackCooldownProgress(0)<.999f) return;
        lab.event(trade?"offer":"strike","hit",hit(lab.c),"hp",target.getHealth(),
                  "cooldown",p.getAttackCooldownProgress(0));
        if(trade) lab.controls.use(); else lab.controls.tap(lab.c.options.keyAttack);
        sent=lab.tick; health=target.getHealth(); strikes++;
    }
}
