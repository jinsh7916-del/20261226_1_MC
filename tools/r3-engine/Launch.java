package trial;
import java.net.URL;
import java.net.URLClassLoader;
import java.nio.file.Paths;
import java.lang.reflect.InvocationTargetException;
import java.util.Arrays;
import java.util.Locale;

public final class Launch {
  public static void main(String[] args) {
    Locale.setDefault(Locale.ROOT);
    try (URLClassLoader tests=new URLClassLoader(
        new URL[]{Paths.get(args[0]).toUri().toURL()}, Launch.class.getClassLoader())) {
      Class.forName("WorldProbe",true,tests).getMethod("run",String[].class)
          .invoke(null,(Object)Arrays.copyOfRange(args,1,args.length));
    } catch(Throwable error) {
      if (error instanceof InvocationTargetException) error=error.getCause();
      error.printStackTrace();
      System.exit(2);
    }
    System.exit(0);
  }
}
