package r3;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.block.BlockState;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.gui.screen.ingame.HandledScreen;
import net.minecraft.client.options.GameOptions;
import net.minecraft.client.options.KeyBinding;
import net.minecraft.item.ItemStack;
import net.minecraft.screen.AbstractFurnaceScreenHandler;
import net.minecraft.screen.ScreenHandler;
import net.minecraft.screen.slot.SlotActionType;
import net.minecraft.util.math.BlockPos;

import java.util.*;

/** A passive transducer. No motion policy, target selection or reference-state reads. */
final class TasIO {
    private final MinecraftClient c;
    private final Plan plan;
    private final Map<String,KeyBinding> bindings = new LinkedHashMap<>();
    private final Set<String> held = new LinkedHashSet<>();
    private final Set<KeyBinding> movement;

    TasIO(MinecraftClient c, Plan plan) {
        this.c = c;
        this.plan = plan;
        GameOptions o = c.options;
        movement = Set.of(o.keyForward, o.keyLeft, o.keyBack, o.keyRight,
                o.keySprint, o.keyJump, o.keySneak);
        for (KeyBinding k : movement) bind(k);
        for (KeyBinding k : o.keysHotbar) bind(k);
        for (KeyBinding k : List.of(o.keyUse, o.keyAttack, o.keyInventory, o.keyDrop, o.keySwapHands)) bind(k);
    }

    private void bind(KeyBinding k) {
        if (!k.isDefault()) throw new IllegalStateException("tas_remapped_key_" + k.getTranslationKey());
        bindings.put(k.getTranslationKey(), k);
    }

    /** Clear actual press bits and vanilla queued presses while preserving timeline holds. */
    void release() { KeyBinding.unpressAll(); }
    void clear() { held.clear(); release(); }

    private ScreenHandler handler() {
        ScreenHandler h = c.player.currentScreenHandler;
        if (!(c.currentScreen instanceof HandledScreen)
                || ((HandledScreen<?>)c.currentScreen).getScreenHandler() != h) {
            throw new IllegalStateException("tas_wrong_screen");
        }
        return h;
    }

    private void click(JsonArray op) {
        ScreenHandler h = handler();
        int slot = op.get(1).getAsInt(), button = op.get(2).getAsInt();
        SlotActionType action = SlotActionType.valueOf(op.get(3).getAsString());
        boolean outside = slot == -999 && action == SlotActionType.PICKUP;
        if (!outside && (slot < 0 || slot >= h.slots.size()))
            throw new IllegalArgumentException("tas_bad_slot_" + slot);
        switch (action) {
            case SWAP:
                if (button == 40 || (button >= 0 && button < 9)) break;
                throw new IllegalArgumentException("tas_bad_swap");
            case PICKUP: case QUICK_MOVE: case THROW: case PICKUP_ALL:
                if (button == 0 || button == 1) break;
                throw new IllegalArgumentException("tas_bad_click_button");
            default:
                throw new IllegalArgumentException("tas_bad_action_" + action);
        }
        c.interactionManager.clickSlot(h.syncId, slot, button, action, c.player);
    }

    private void key(JsonArray op, boolean tap) {
        String name = op.get(1).getAsString();
        KeyBinding binding = bindings.get(name);
        if (binding == null) throw new IllegalArgumentException("tas_unknown_key_" + name);
        boolean down = tap || op.get(2).getAsBoolean();
        if (!down) {
            held.remove(name);
            binding.setPressed(false);
            return;
        }
        if (c.currentScreen != null) throw new IllegalStateException("tas_key_in_screen_" + name);
        if (!tap && !held.add(name)) return;
        // Movement is level-triggered. Attack/use also need the initial press edge.
        if (!tap || movement.contains(binding)) binding.setPressed(true);
        if (!movement.contains(binding)) KeyBinding.onKeyPressed(binding.getDefaultKey());
    }

    /** Invoke once per accepted tick. Vanilla has already performed this tick's raycast. */
    void submit(JsonObject row) {
        release();
        if (c.currentScreen == null)
            for (String name : held) bindings.get(name).setPressed(true);
        if (row == null) return;
        if (row.has("look")) {
            JsonArray look = row.getAsJsonArray("look");
            float yaw = look.get(0).getAsFloat(), pitch = look.get(1).getAsFloat();
            if (!Float.isFinite(yaw) || !Float.isFinite(pitch) || Math.abs(pitch) > 90)
                throw new IllegalArgumentException("tas_angle");
            c.player.yaw = yaw;
            c.player.pitch = pitch;
        }
        if (!row.has("ops")) return;
        for (JsonElement element : row.getAsJsonArray("ops")) {
            JsonArray op = element.getAsJsonArray();
            String verb = op.get(0).getAsString();
            switch (verb) {
                case "hold": key(op, false); break;
                case "tap": key(op, true); break;
                case "click_slot": click(op); break;
                case "close_screen":
                    handler();
                    c.player.closeHandledScreen();
                    // Closing may poll the physical keyboard. Reassert only timeline holds.
                    release();
                    for (String name : held) bindings.get(name).setPressed(true);
                    break;
                default: throw new IllegalArgumentException("tas_unknown_op_" + verb);
            }
        }
    }

    Map<String,Object> sample() {
        Map<String,Object> s = Observation.sample(c, plan, new Observation.Ring(c, plan));
        s.put("verticalCollision", c.player.verticalCollision);
        s.put("sprinting", c.player.isSprinting());
        s.put("sneaking", c.player.isSneaking());
        s.put("water", c.player.isTouchingWater());
        s.put("breaking", c.interactionManager.isBreakingBlock());
        s.put("held", new ArrayList<>(held));
        ItemStack cursor = c.player.inventory.getCursorStack();
        s.put("cursor", new Object[]{Observation.item(cursor), cursor.getCount(), cursor.getDamage()});
        ScreenHandler h = c.player.currentScreenHandler;
        s.put("handler", h.getClass().getSimpleName());
        s.put("syncId", h.syncId);
        s.put("slotCount", h.slots.size());
        List<Object> slots = new ArrayList<>();
        for (int i = 0; i < h.slots.size(); i++) {
            ItemStack st = h.getSlot(i).getStack();
            if (!st.isEmpty()) slots.add(new Object[]{i, Observation.item(st), st.getCount(), st.getDamage()});
        }
        s.put("slots", slots);
        if (h instanceof AbstractFurnaceScreenHandler) {
            AbstractFurnaceScreenHandler f = (AbstractFurnaceScreenHandler)h;
            s.put("furnace", Lab.fields("burning", f.isBurning(), "cook", f.getCookProgress(),
                    "fuel", f.getFuelProgress()));
        }
        return s;
    }

    /** Read only the local client's replicated non-air blocks. Includes fluid levels and facings. */
    List<Object> scan(int x, int y, int z, int radius) {
        if (radius < 0 || radius > 32) throw new IllegalArgumentException("tas_radius_0_to_32");
        List<Object> results = new ArrayList<>();
        BlockPos center = new BlockPos(x, y, z);
        for (BlockPos p : BlockPos.iterate(center.add(-radius, -radius, -radius),
                center.add(radius, radius, radius))) {
            BlockState b = c.world.getBlockState(p);
            if (!b.isAir()) results.add(new Object[]{p.getX(),p.getY(),p.getZ(),Observation.block(b), b.toString()});
        }
        return results;
    }
}
