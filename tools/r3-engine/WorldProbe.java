import java.util.*;
import java.io.*;
import java.nio.file.*;
import java.net.Proxy;
import com.mojang.authlib.GameProfile;
import net.minecraft.server.MinecraftServer;

// Version-pinned single-threaded test fixture. No server main, listener, client or login.
public final class WorldProbe {
  static final class Listener implements zm {
    public void a(bph p){}
    public void a(bph p,chc s){}
    public void b(){}
  }
  static PrintWriter log;
  static void check(boolean ok, String msg){if(!ok)throw new IllegalStateException(msg);}
  static void event(String fmt,Object... args){log.printf(fmt+"%n",args);log.flush();}
  public static void run(String[] args) throws Exception {
    check(args.length==1 && Files.isRegularFile(Paths.get("trial-copy.marker")),"Missing fixture marker");
    j.h();uj.a();uj.c();
    dae saves=dae.a(Paths.get("saves"));
    try(dae.a access=saves.c("Lab");
        aar<aap> packs=new aar<aap>(aap::new,new aau());
        PrintWriter events=new PrintWriter(Files.newBufferedWriter(Paths.get("trace.jsonl"),StandardOpenOption.CREATE_NEW))){
      log=events;
      bpn set=MinecraftServer.a(packs,bpn.a,true);
      uw resources=uw.a(packs.f(),da.a.a,2,v.f(),Runnable::run).get();
      resources.i();
      gm.a registry=gm.b();
      dal data=access.a(ue.a(lp.a,resources.h(),registry),set);
      check(data!=null && data.z().b()==1764513580L,"Not a seeded fixture");
      Path local=Paths.get("fixture.properties");
      Files.writeString(local,"view-distance=3\n",StandardOpenOption.CREATE_NEW);
      yd host=new yd(Thread.currentThread(),registry,access,packs,resources,data,new yf(local),
          aep.a(),null,null,new abl(null,new File("fixture-names.json")),n -> new Listener());
      host.a(new yc(host,registry,access.b()));
      try{
        java.lang.reflect.Method loadWorlds=MinecraftServer.class.getDeclaredMethod("a",zm.class);
        loadWorlds.setAccessible(true);
        loadWorlds.invoke(host,new Listener());
        zd ow=host.D();
        event("{\"event\":\"ready\",\"seed\":%d,\"case\":\"%s\"}",ow.B(),args[0]);
        if(Files.exists(Paths.get("gate.tsv"))) gate(host,ow,args[0]);
        else trial(host,ow,args[0]);
        event("{\"event\":\"pass\"}");
      } finally {host.close();}
    }
  }
  static ze player(MinecraftServer host,zd world){
    ze p=new ze(host,world,new GameProfile(new UUID(0,42),"R3unit"),new zf(world));
    p.d.a(bpy.a("survival"));
    check(p.d.b()==bpy.a("survival") && !p.a_() && !p.b_(),"Mode not survival");
    return p;
  }
  static void trial(MinecraftServer host,zd w,String id)throws Exception{
    // Preset only the starting pose and inventory. The item and frame perform the updates.
    ze p=player(host,w);
    List<String> lines=Files.readAllLines(Paths.get("eyes.tsv"));
    check(lines.size()==13,"wrong count");
    String[] pose=lines.get(0).split("\\t");
    p.b(Double.parseDouble(pose[0]), Double.parseDouble(pose[1]),Double.parseDouble(pose[2]),0F,0F);
    p.a(anf.a,new bki(gl.am.a(new uh("minecraft:ender_eye")),12));
    check(active(w)==0,"dirty portal");
    for(int n=1;n<=12;n++){
      String[] row=lines.get(n).split("\\t");
      fu target=new fu(Integer.parseInt(row[0]),Integer.parseInt(row[1]),Integer.parseInt(row[2]));
      p.aJ=p.p=Float.parseFloat(row[3]); p.q=Float.parseFloat(row[4]);
      cfj before=w.d_(target);
      check(before.b() instanceof bxm && !before.c(bxm.b),"expected empty frame "+target);
      dej ray=p.a(4.5,1F,false);
      check(ray instanceof deh && ((deh)ray).a().equals(target),"bad ray for "+target+" eye="+p.cF()+" at "+n);
      bki hand=p.b(anf.a);
      int count=hand.E();
      ang result=p.d.a(p,w,hand,anf.a,(deh)ray);
      boolean eye=w.d_(target).c(bxm.b);
      int portal=active(w);
      event("{\"event\":\"use\",\"step\":%d,\"target\":[%s,%s,%s],\"yaw\":%.4f,\"pitch\":%.4f,\"eye\":%b,\"before\":%d,\"after\":%d,\"result\":\"%s\",\"active\":%d,\"feet\":[%.5f,%.5f,%.5f]}",n,row[0],row[1],row[2],p.p,p.q,eye,count,hand.E(),result,portal,p.cC(),p.cD(),p.cG());
      check(eye && hand.E()==count-1 && count==13-n && portal==(n<12?0:9),"step "+n);
    }
  }
  static void gate(MinecraftServer host,zd ow,String id)throws Exception{
    boolean first=id.equals("C04");
    zd nether=host.a(bqb.h);
    zd start=first?ow:nether, dest=first?nether:ow;
    List<String> plan=Files.readAllLines(Paths.get("gate.tsv"));
    check(plan.size()==11,"expected 10-block frame");
    String[] xyz=plan.get(0).split("\\t");
    double x=Double.parseDouble(xyz[0]),y=Double.parseDouble(xyz[1]),z=Double.parseDouble(xyz[2]);
    fu pos=new fu(x,y,z);
    int placed=0;
    bvr obsidian=gl.aj.a(new uh("minecraft:obsidian"));
    for(int n=1;n<=10;n++){
      String[] point=plan.get(n).split("\\t");
      fu cell=new fu(Integer.parseInt(point[0]),Integer.parseInt(point[1]),Integer.parseInt(point[2]));
      if(start.d_(cell).b()==obsidian)continue;
      check(start.w(cell),"blocked frame at "+cell+" by "+start.d_(cell));
      check(start.a(cell,obsidian.n(),3),"could not build frame");
      placed++;
    }
    // This fixture tests contact and travel after construction. No fluid or tool simulation.
    check(placed==(first?5:10),"unexpected frame terrain");
    check(bzm.a((bqc)start,pos),"portal activation failed");
    cfj portal=start.d_(pos);
    check(portal.b() instanceof bzm,"source not active");
    ze p=player(host,start);
    new zv(host,new me(nj.a),p); // disconnected packet handler, no network connection
    p.b(x,y,z,0F,0F);
    java.lang.reflect.Method charge=aom.class.getDeclaredMethod("bg");
    charge.setAccessible(true);
    int calls=0;
    // Only the contact callback and portal processing run here. These calls are not game ticks.
    while(p.u()==start && calls<110){
      // Select the Entity collision overload, not player attack.
      ((bzm)portal.b()).a(portal,(bqb)start,pos,(aom)p);
      charge.invoke(p);
      calls++;
    }
    check(p.u()==dest,"no change of dimension, calls="+calls+" world="+p.u().W()+" dest="+dest.W());
    int fx=(int)Math.floor(p.cC()),fy=(int)Math.floor(p.cD()),fz0=(int)Math.floor(p.cG());
    int blocks=0,ax=Integer.MAX_VALUE,ay=Integer.MAX_VALUE,az=Integer.MAX_VALUE,bx=Integer.MIN_VALUE,bz=Integer.MIN_VALUE;
    for(int i=fx-4;i<=fx+4;i++)for(int j=fy-4;j<=fy+4;j++)for(int k=fz0-4;k<=fz0+4;k++){
      if(dest.d_(new fu(i,j,k)).b() instanceof bzm){
        blocks++;ax=Math.min(ax,i);ay=Math.min(ay,j);az=Math.min(az,k);
        bx=Math.max(bx,i);bz=Math.max(bz,k);
      }
    }
    check(blocks==6 && (bx-ax)+(bz-az)==1,"unexpected destination portal count "+blocks);
    event("{\"event\":\"portal\",\"origin\":[%.5f,%.5f,%.5f],\"placed\":%d,\"calls\":%d,\"destination\":\"%s\",\"feet\":[%.5f,%.5f,%.5f],\"lowest_min\":[%d,%d,%d],\"axis\":\"%s\",\"portal_blocks\":%d}",x,y,z,placed,calls,first?"nether":"overworld",p.cC(),p.cD(),p.cG(),ax,ay,az,bx==ax?"z":"x",blocks);
  }
  static int active(zd w){
    int i=0;
    for(int x=-1326;x<=-1324;x++)for(int z=732;z<=734;z++)
      if(w.d_(new fu(x,33,z)).b()==gl.aj.a(new uh("minecraft:end_portal")))i++;
    return i;
  }
}
