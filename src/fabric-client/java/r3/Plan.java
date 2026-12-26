package r3;

import net.minecraft.util.math.*;
import java.util.List;

/** Serialized by the planner. Coordinates are kept separate from runtime state. */
final class Plan {
    String world, task, side, mode, dimension;
    double[] start, feet;
    int[] gate_center;
    int[][] routeFrame;
    int[] expectedAnchor;
    int[] chest;
    int lootEnd;
    int initialEyes, initialPearls;
    Casting cast;
    static final class Casting {
        int[] water;
        int[][] lava_sources, cast_order;
        double[][] ray_targets_in_order;
    }
    List<String> prepare;
    List<Target> sequence;
    List<Leg> legs, construction;
    List<String> skills;
    double[] gateFeet;
    float[] throwAngles;
    static final class Leg {
        String op;
        double[] point;
    }
    int confirmTicks, maxTicks, settleTicks;
    transient BlockPos center;

    static final class Target {
        int[] pos;
        double[] hit_top;
        Double yaw;
        double pitch;
        transient BlockPos frame;
    }

    static Vec3d vec(double[] a) { return new Vec3d(a[0],a[1],a[2]); }
    static BlockPos block(int[] a) { return new BlockPos(a[0],a[1],a[2]); }
    void init() {
        center=block(gate_center);
        for(Target t:sequence) t.frame=block(t.pos);
        if(skills==null || skills.isEmpty() || sequence.size()!=12 || !world.equals("R3Lab") || confirmTicks<1 || maxTicks>2400)
            throw new IllegalArgumentException("bad_plan");
    }
}
