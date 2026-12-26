package r3;

interface Skill {
    void step(Observation.Ring ring);
    static Skill create(Session lab) {
        switch(lab.name) {
            case "bridge": return new Bridge(lab);
            case "pearl": return new Pearl(lab);
            case "combat": case "barter": return new EntitySkill(lab);
            case "cast": return new CastPortal(lab);
            case "travel": return new PortalTravel(lab);
            case "build": return new BuildGate(lab);
            case "craft": return new CraftEyes(lab);
            case "loot": case "continue":
            case "approach": return new Approach(lab);
            case "fill": return new FillFrames(lab);
            case "motion": return new Motion(lab);
            case "observe":
                return ring -> {
                    if(lab.elapsed()>=30) lab.complete(ring.frames==12 && ring.mask==0 && ring.portal==0,
                            ring.frames==12 && ring.mask==0 && ring.portal==0?"observed":"invalid_ring");
                };
            default: throw new IllegalArgumentException("unknown_task");
        }
    }
}
