package r3;

import net.minecraft.block.*;
import net.minecraft.client.MinecraftClient;
import net.minecraft.item.*;
import net.minecraft.util.hit.*;
import net.minecraft.util.math.*;
import net.minecraft.world.RayTraceContext;
import static r3.Observation.*;

/** R3 C04 one-bucket trial. Each stage sends at most one use and observes both world and hand. */
final class CastPortal implements Skill {
    enum Stage { WATER, SCOOP, POUR, TOP, DRAIN, CLEAR, LIGHT }
    private final Session lab;
    private final MinecraftClient c;
    private final Controls keys;
    private final Plan.Casting cast;
    private final BlockPos water, dam=new BlockPos(167,51,-319), gate=new BlockPos(167,51,-320);
    private final int pours;
    private Stage stage=Stage.WATER;
    private int index, age, sent, delay;
    private boolean aimed;

    CastPortal(Session l) {
        lab=l; c=l.c; keys=l.controls; cast=l.plan.cast;
        water=Plan.block(cast.water);
        pours=lab.plan.mode.equals("three")?3:5;
    }
    private void advance(Stage next,int wait) {
        aimed=false; stage=next; age=sent=0; delay=wait;
    }
    private boolean is(BlockPos p, Block block) { return c.world.getBlockState(p).getBlock()==block; }
    private boolean held(Item item) { return c.player.getMainHandStack().getItem()==item; }
    private BlockHitResult ray(boolean scoop) {
        Vec3d eye=c.player.getCameraPosVec(1);
        return c.world.rayTrace(new RayTraceContext(eye,eye.add(c.player.getRotationVec(1).multiply(5)),
                RayTraceContext.ShapeType.OUTLINE,scoop?RayTraceContext.FluidHandling.SOURCE_ONLY:
                RayTraceContext.FluidHandling.NONE,c.player));
    }
    private boolean ready(Item item,Vec3d aim) {
        if(!lab.equip(item)) return false;
        if(!aimed) {
            aimed=true;
            keys.aim(aim);
            return false;
        }
        if(age<2) return false;
        if(!held(item) || (c.crosshairTarget!=null
                && c.crosshairTarget.getType()==HitResult.Type.ENTITY)) {
            lab.complete(false,"cast_hand_or_entity_"+stage); return false;
        }
        return true;
    }
    private void click(BlockPos pos,boolean scoop,boolean bucket) {
        HitResult r=bucket?ray(scoop):c.crosshairTarget;
        if(r==null || r.getType()!=HitResult.Type.BLOCK) { lab.complete(false,"cast_ray_miss_"+stage); return; }
        BlockHitResult b=(BlockHitResult)r;
        BlockPos at=scoop?b.getBlockPos():b.getBlockPos().offset(b.getSide());
        lab.event("cast_input","stage",stage,"number",index+1,"hitBlock",xyz(b.getBlockPos()),"point",xyz(b.getPos()),
            "face",b.getSide().name(),"target",xyz(pos),"actual",xyz(at),"hand",item(c.player.getMainHandStack()));
        if(!at.equals(pos) || (scoop && !c.world.getFluidState(pos).isStill())) {
            lab.complete(false,"cast_target_"+stage+"_"+index); return;
        }
        keys.use(); sent=age;
    }
    public void step(Ring ring) {
        if(c.player.getPos().distanceTo(Plan.vec(lab.plan.start))>.10 || !c.player.isOnGround()) {
            lab.complete(false,"cast_moved"); return;
        }
        if(delay>0) { delay--; return; }
        age++;
        if(age>280 || (sent>0 && age-sent>40)) { lab.complete(false,"cast_timeout_"+stage+"_"+index); return; }
        if(age==1) lab.event("cast_stage","stage",stage,"index",index);
        BlockPos pos;
        switch(stage) {
            case WATER:
                if(sent==0) {
                    if(ready(Items.WATER_BUCKET,Plan.vec(cast.ray_targets_in_order[0]))) click(water,false,true);
                } else if(held(Items.BUCKET) && is(water,Blocks.WATER) && is(gate,Blocks.WATER)) {
                    lab.event("placed_water","source",xyz(water),"flowTicks",age-sent);
                    advance(Stage.SCOOP,0);
                }
                break;
            case SCOOP:
                pos=Plan.block(cast.lava_sources[index]);
                if(sent==0) {
                    if(!is(pos,Blocks.LAVA) || !c.world.getFluidState(pos).isStill()) {
                        lab.complete(false,"lost_lava_source_"+index); return;
                    }
                    if(ready(Items.BUCKET,Vec3d.ofCenter(pos))) click(pos,true,true);
                } else if(held(Items.LAVA_BUCKET) && !c.world.getFluidState(pos).isStill()) {
                    lab.event("scooped","number",index+1,"source",xyz(pos));
                    advance(Stage.POUR,0);
                }
                break;
            case POUR: case TOP:
                pos=Plan.block(cast.cast_order[index]);
                boolean top=stage==Stage.TOP;
                if(sent==0) {
                    if(ready(top?Items.OBSIDIAN:Items.LAVA_BUCKET,
                            Plan.vec(cast.ray_targets_in_order[index+1]))) click(pos,false,!top);
                } else if(is(pos,Blocks.OBSIDIAN) && (top?total(c.player,Items.OBSIDIAN)==lab.before(Items.OBSIDIAN)-(index-pours+1):held(Items.BUCKET))) {
                    lab.event(top?"placed_top":"cast","number",index+1,"block",xyz(pos),"delayTicks",age-sent);
                    index++;
                    advance(index==5?Stage.DRAIN:index>=pours?Stage.TOP:Stage.SCOOP,0);
                } else if(age-sent==16) {
                    lab.event("cast_pending","pos",xyz(pos),"block",block(c.world.getBlockState(pos)),
                            "hand",item(c.player.getMainHandStack()));
                }
                break;
            case DRAIN:
                if(sent==0) {
                    if(ready(Items.BUCKET,Plan.vec(cast.ray_targets_in_order[6]))) click(water,true,true);
                } else if(held(Items.WATER_BUCKET) && !is(water,Blocks.WATER)) {
                    lab.event("drained","source",xyz(water),"obsidianLeft",total(c.player,Items.OBSIDIAN));
                    advance(Stage.CLEAR,25);
                }
                break;
            case CLEAR:
                if(sent==0) {
                    if(!ready(Items.IRON_PICKAXE,Vec3d.ofCenter(dam))) return;
                    if(!is(dam,Blocks.COBBLESTONE) || c.crosshairTarget.getType()!=HitResult.Type.BLOCK
                            || !((BlockHitResult)c.crosshairTarget).getBlockPos().equals(dam)) {
                        lab.complete(false,"dam_guard"); return;
                    }
                    keys.hold(c.options.keyAttack,true); sent=age;
                } else if(!is(dam,Blocks.COBBLESTONE)) {
                    keys.hold(c.options.keyAttack,false);
                    lab.event("cleared_dam","pos",xyz(dam));
                    advance(Stage.LIGHT,4);
                }
                break;
            case LIGHT:
                if(sent==0) {
                    if(!ready(Items.FIRE_CHARGE,Vec3d.ofBottomCenter(gate))) return;
                    for(int x=0;x<2;x++) for(int y=0;y<3;y++)
                        if(!c.world.getBlockState(gate.add(x,y,0)).isAir()) return;
                    if(c.crosshairTarget==null || c.crosshairTarget.getType()!=HitResult.Type.BLOCK
                        || !((BlockHitResult)c.crosshairTarget).getBlockPos().equals(gate.down())
                        || ((BlockHitResult)c.crosshairTarget).getSide()!=Direction.UP) {
                        keys.aim(Vec3d.ofBottomCenter(gate)); return;
                    }
                    lab.event("dry","waitTicks",age);
                    click(gate,false,false);
                } else if(is(gate,Blocks.NETHER_PORTAL) && total(c.player,Items.FIRE_CHARGE)==lab.before(Items.FIRE_CHARGE)-1) {
                    lab.event("lit","pos",xyz(gate),"pours",pours,"obsidianLeft",total(c.player,Items.OBSIDIAN));
                    lab.complete(true,"cast_lit");
                }
                break;
            default: throw new IllegalStateException("bad_cast_stage");
        }
    }
}
