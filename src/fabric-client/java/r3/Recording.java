package r3;

import net.minecraft.client.util.Window;
import org.lwjgl.opengl.GL11;
import org.lwjgl.opengl.GL12;
import org.lwjgl.opengl.GL30;
import java.io.*;
import java.nio.ByteBuffer;
import java.nio.channels.*;
import java.nio.file.*;

import static java.nio.file.StandardOpenOption.*;

// Read only the finished GLFW client area before swap. Never sample the desktop.
final class Recording implements Closeable {
    private final WritableByteChannel video;
    private Process encoder;
    private final PrintWriter index;
    private final int w, h;
    private final ByteBuffer bgr;
    private long last = -100;
    int count;

    Recording(Path dir, Window window) throws IOException {
        w = window.getFramebufferWidth();
        h = window.getFramebufferHeight();
        if (w < 320 || h < 200 || w > 3840 || h > 2160) throw new IOException("bad_window_size");
        bgr = ByteBuffer.allocateDirect(3 * w * h);
        if (Tas.enabled()) {
            encoder = new ProcessBuilder(System.getProperty("tas.ffmpeg"), "-v","error","-n",
                "-f","rawvideo","-pixel_format","bgr24","-video_size",w+"x"+h,"-framerate","20","-i","pipe:0",
                "-an","-vf","vflip,pad=ceil(iw/2)*2:ceil(ih/2)*2","-c:v","libx264","-threads","2",
                "-preset","veryfast","-crf","18","-pix_fmt","yuv420p","-movflags","+frag_keyframe+empty_moov",
                dir.resolve("window.mp4").toString()).redirectError(ProcessBuilder.Redirect.INHERIT).start();
            video = Channels.newChannel(encoder.getOutputStream());
        } else video = FileChannel.open(dir.resolve("window.bgr"), CREATE_NEW, WRITE);
        index = new PrintWriter(Files.newBufferedWriter(dir.resolve("frames.csv"), CREATE_NEW));
        index.println("frame,ms,tick,width,height");
    }

    void capture(Window win, long ms, long tick) throws IOException {
        if (ms - last < 42) return;
        if (win.getFramebufferWidth() != w || win.getFramebufferHeight() != h)
            throw new IOException("window_resized");
        if (GL11.glGetInteger(GL30.GL_READ_FRAMEBUFFER_BINDING) != 0)
            throw new IOException("unexpected_read_framebuffer");
        int align = GL11.glGetInteger(GL11.GL_PACK_ALIGNMENT);
        int buffer = GL11.glGetInteger(GL11.GL_READ_BUFFER);
        try {
            GL11.glReadBuffer(GL11.GL_BACK);
            GL11.glPixelStorei(GL11.GL_PACK_ALIGNMENT, 1);
            bgr.clear();
            GL11.glReadPixels(0, 0, w, h, GL12.GL_BGR, GL11.GL_UNSIGNED_BYTE, bgr);
        } finally {
            GL11.glPixelStorei(GL11.GL_PACK_ALIGNMENT, align);
            GL11.glReadBuffer(buffer);
        }
        while (bgr.hasRemaining()) video.write(bgr);
        index.println((count++) + "," + ms + "," + tick + "," + w + "," + h);
        if (index.checkError()) throw new IOException("frame_index_write_failed");
        last = ms;
    }

    public void close() throws IOException {
        index.close(); video.close();
        if (encoder!=null) try {
            if (encoder.waitFor()!=0) throw new IOException("encoder_exit");
        } catch(InterruptedException e) { Thread.currentThread().interrupt(); throw new IOException(e); }
    }
}
