package r3;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.util.ArrayDeque;
import java.util.Map;
import java.util.Random;
import java.util.TreeMap;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ConcurrentSkipListMap;
import java.util.function.Supplier;
import net.minecraft.entity.Entity;
import net.minecraft.entity.EntityType;
import net.minecraft.util.math.Vec3d;
import net.minecraft.world.World;

/** One JVM per trial. Every stream is seeded at allocation, never at a movement or checkpoint. */
public final class FixedRandom {
    private FixedRandom() {}
    public interface Holder { Random r3Random(); }
    public interface BlockClock { int r3BlockSeed(); }
    private static final Map<String, Stream> shared = new ConcurrentSkipListMap<>();
    private static final Map<String, Integer> instances = new ConcurrentHashMap<>();
    private static final ThreadLocal<String> origin = new ThreadLocal<>();
    private static final ThreadLocal<ArrayDeque<Stream>> owners = ThreadLocal.withInitial(ArrayDeque::new);
    private static JsonObject lastPearl;

    private static long seed(String key) {
        long h = 0xcbf29ce484222325L ^ 1764513580L;
        for (int i = 0; i < key.length(); ++i) h = (h ^ key.charAt(i)) * 0x100000001b3L;
        h = (h ^ (h >>> 30)) * 0xbf58476d1ce4e5b9L;
        h = (h ^ (h >>> 27)) * 0x94d049bb133111ebL;
        return h ^ (h >>> 31);
    }

    // Preserve Java 11 Random's algorithms, including rejection sampling and the Gaussian cache.
    private static class Stream extends Random {
        final String id;
        private long calls, gaussian, trace;
        private Map<String,Stream> parts;

        Stream(String key) {
            super(seed(key));
            id = Long.toHexString(seed(key));
        }

        @Override protected synchronized int next(int bits) {
            int value = super.next(bits);
            ++calls;
            trace = Long.rotateLeft(trace, 9) ^ (((long)bits << 32) | Integer.toUnsignedLong(value));
            return value;
        }

        @Override public synchronized double nextGaussian() {
            double result = super.nextGaussian();
            ++gaussian;
            trace = Long.rotateLeft(trace, 9) ^ Double.doubleToLongBits(result);
            return result;
        }

        Stream part(String name) {
            if (parts == null) parts = new TreeMap<>();
            return parts.computeIfAbsent(name, n -> new Stream(id + "/" + n));
        }

        synchronized String report() {
            String s = id + ":" + calls + ":" + gaussian + ":" + Long.toHexString(trace);
            if (parts != null)
                for (Map.Entry<String,Stream> p : parts.entrySet())
                    s += "/" + p.getKey() + "=" + p.getValue().report();
            return s;
        }
    }

    // Task timers and world queries during Brain.tick draw from the brain owner's world substream.
    // A villager therefore doesn't inherit a different timer because of an extra distant chunk tick.
    private static final class WorldStream extends Stream {
        WorldStream(String key) { super(key); }
        @Override protected int next(int bits) {
            Stream owner = owners.get().peek();
            return owner == null ? super.next(bits) : owner.part("brain").next(bits);
        }
        @Override public double nextGaussian() {
            Stream owner = owners.get().peek();
            return owner == null ? super.nextGaussian() : owner.part("brain").nextGaussian();
        }
    }

    public static Random newWorld(String dimension, boolean client, boolean blockClock) {
        if (client || !FixedWorld.randomized()) return new Random();
        if (blockClock) return shared.computeIfAbsent(dimension + "/lcg", Stream::new);
        return new WorldStream(dimension + "/world");
    }

    public static Random shared(World world, String role) {
        return shared.computeIfAbsent(world.getRegistryKey().getValue() + "/" + role, Stream::new);
    }

    public static Random region(World world, int x, int z, int width) {
        return new Stream(world.getRegistryKey().getValue() + "/region/" + x + "/" + z + "/" + width);
    }

    /** Scope covers construction and NBT deserialization. Preserve nesting for passengers. */
    public static <T> T at(String source, Supplier<T> fn) {
        String outer = origin.get();
        origin.set(source);
        try { return fn.get(); }
        finally { if (outer == null) origin.remove(); else origin.set(outer); }
    }

    public static Random newEntity(EntityType<?> type, World world) {
        if (!FixedWorld.randomized() || world == null || world.isClient) return new Random();
        String source = origin.get();
        if (source == null) source = world.getServer().isOnThread() ? "spawn" : "worker";
        String key = world.getRegistryKey().getValue() + "/" + EntityType.getId(type) + "/" + source;
        return new Stream(key + "/" + instances.merge(key, 1, Integer::sum));
    }

    private static Stream stream(Entity e) {
        Random r = ((Holder)e).r3Random();
        return r instanceof Stream ? (Stream)r : null;
    }

    public static void enter(Entity e) {
        Stream s = stream(e);
        if (s != null) owners.get().push(s);
    }

    public static void leave(Entity e) {
        if (stream(e) != null) owners.get().pop();
    }

    public static Random brainSource(Random fallback, String role) {
        if (!FixedWorld.randomized()) return fallback;
        Stream owner = owners.get().peek();
        return owner == null ? fallback : owner.part(role);
    }

    public static double livingAngle(Entity e) {
        Stream s = stream(e);
        return s == null ? Math.random() : s.part("init").nextDouble();
    }

    public static String entity(Entity e) {
        Stream s = stream(e);
        return s == null ? "" : s.report();
    }

    public static String world(World w) {
        return w.random instanceof Stream ? ((Stream)w.random).report() + "/lcg=" + ((BlockClock)w).r3BlockSeed() : "";
    }

    private static JsonArray vector(Vec3d v) {
        JsonArray a = new JsonArray();
        a.add(v.x); a.add(v.y); a.add(v.z);
        return a;
    }

    public static void pearl(Entity e, double[] samples) {
        JsonObject p = new JsonObject();
        p.addProperty("worldTime", e.world.getTime());
        p.addProperty("source", entity(e));
        p.add("gaussian", vector(new Vec3d(samples[0], samples[1], samples[2])));
        p.add("pos", vector(e.getPos()));
        p.add("velocity", vector(e.getVelocity()));
        lastPearl = p;
    }

    /** Read-only snapshot. Persist the last throw even when impact has removed the pearl. */
    public static JsonObject extra() {
        JsonObject o = new JsonObject();
        shared.forEach((k, v) -> o.addProperty(k, v.report()));
        if (lastPearl != null) o.add("pearl", lastPearl);
        return o;
    }
}
