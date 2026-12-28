package org.bb.bbv4;

import android.hardware.display.VirtualDisplay;
import android.media.*;
import android.media.projection.MediaProjection;
import android.os.Handler;
import android.os.Looper;
import android.view.Surface;
import java.nio.ByteBuffer;

/** Records the screen plus system (playback) sound into one MP4. */
public class SystemRecorder {
    private MediaProjection projection;
    private VirtualDisplay display;
    private MediaCodec video, audio;
    private AudioRecord record;
    private MediaMuxer muxer;
    private Thread videoThread, audioThread;
    private volatile boolean running;
    private boolean muxing;
    private int tracks;
    private volatile String failure;

    public void start(MediaProjection p, int w, int h, int fps, int bitrate,
                      int dpi, String path) throws Exception {
        // many phone encoders fail above 1280, so scale down and keep the shape
        float scale = Math.min(1f, 1280f / Math.max(w, h));
        w = Math.round(w * scale / 16) * 16;
        h = Math.round(h * scale / 16) * 16;
        projection = p;
        projection.registerCallback(new MediaProjection.Callback() {},
                new Handler(Looper.getMainLooper()));

        MediaFormat vf = MediaFormat.createVideoFormat("video/avc", w, h);
        vf.setInteger(MediaFormat.KEY_COLOR_FORMAT,
                MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface);
        vf.setInteger(MediaFormat.KEY_BIT_RATE, bitrate);
        vf.setInteger(MediaFormat.KEY_FRAME_RATE, fps);
        vf.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 1);
        video = MediaCodec.createEncoderByType("video/avc");
        video.configure(vf, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE);
        Surface surface = video.createInputSurface();

        MediaFormat af = MediaFormat.createAudioFormat("audio/mp4a-latm", 44100, 2);
        af.setInteger(MediaFormat.KEY_AAC_PROFILE,
                MediaCodecInfo.CodecProfileLevel.AACObjectLC);
        af.setInteger(MediaFormat.KEY_BIT_RATE, 128000);
        af.setInteger(MediaFormat.KEY_MAX_INPUT_SIZE, 16384);
        audio = MediaCodec.createEncoderByType("audio/mp4a-latm");
        audio.configure(af, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE);

        AudioPlaybackCaptureConfiguration config =
                new AudioPlaybackCaptureConfiguration.Builder(projection)
                        .addMatchingUsage(AudioAttributes.USAGE_MEDIA)
                        .addMatchingUsage(AudioAttributes.USAGE_GAME)
                        .addMatchingUsage(AudioAttributes.USAGE_UNKNOWN)
                        .build();
        int min = AudioRecord.getMinBufferSize(44100,
                AudioFormat.CHANNEL_IN_STEREO, AudioFormat.ENCODING_PCM_16BIT);
        record = new AudioRecord.Builder()
                .setAudioFormat(new AudioFormat.Builder()
                        .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                        .setSampleRate(44100)
                        .setChannelMask(AudioFormat.CHANNEL_IN_STEREO)
                        .build())
                .setBufferSizeInBytes(Math.max(min * 4, 32768))
                .setAudioPlaybackCaptureConfig(config)
                .build();

        muxer = new MediaMuxer(path, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4);
        video.start();
        audio.start();
        record.startRecording();
        running = true;
        display = projection.createVirtualDisplay("BBV4ScreenCapture", w, h, dpi,
                16, surface, null, null);

        videoThread = new Thread(new Runnable() { public void run() { videoLoop(); } });
        audioThread = new Thread(new Runnable() { public void run() { audioLoop(); } });
        videoThread.start();
        audioThread.start();
    }

    private synchronized int addTrack(MediaFormat format) {
        int index = muxer.addTrack(format);
        if (++tracks == 2) {
            muxer.start();
            muxing = true;
            notifyAll();
        }
        return index;
    }

    private synchronized void write(int track, ByteBuffer data,
                                    MediaCodec.BufferInfo info) {
        while (!muxing && running) {
            try { wait(100); } catch (InterruptedException e) { return; }
        }
        boolean config = (info.flags & MediaCodec.BUFFER_FLAG_CODEC_CONFIG) != 0;
        if (muxing && !config && info.size > 0) {
            muxer.writeSampleData(track, data, info);
        }
    }

    private int drain(MediaCodec codec, int track, long timeoutUs) {
        MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
        while (true) {
            int i = codec.dequeueOutputBuffer(info, timeoutUs);
            if (i == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                track = addTrack(codec.getOutputFormat());
            } else if (i >= 0) {
                if (track >= 0) write(track, codec.getOutputBuffer(i), info);
                codec.releaseOutputBuffer(i, false);
                if ((info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0) return track;
            } else {
                return track;
            }
        }
    }

    private void videoLoop() {
        try {
            int track = -1;
            while (running) track = drain(video, track, 10000);
            video.signalEndOfInputStream();
            drain(video, track, 100000);
        } catch (Exception e) {
            fail("video", e);
        }
    }

    private void fail(String part, Exception e) {
        android.util.Log.e("SystemRecorder", part + " failed", e);
        if (running) failure = part + " encoder failed: " + e;
        running = false;
    }

    private void audioLoop() {
        try {
        int track = -1;
        while (running) {
            int i = audio.dequeueInputBuffer(10000);
            if (i >= 0) {
                ByteBuffer in = audio.getInputBuffer(i);
                int n = record.read(in, Math.min(in.capacity(), 4096));
                audio.queueInputBuffer(i, 0, Math.max(n, 0),
                        System.nanoTime() / 1000, 0);
            }
            track = drain(audio, track, 0);
        }
        } catch (Exception e) {
            fail("audio", e);
        }
    }

    public void stop() throws Exception {
        running = false;
        try {
            if (videoThread != null) videoThread.join(2000);
            if (audioThread != null) audioThread.join(2000);
        } catch (InterruptedException ignored) {}
        try { if (display != null) display.release(); } catch (Exception ignored) {}
        try { record.stop(); record.release(); } catch (Exception ignored) {}
        try { video.stop(); video.release(); } catch (Exception ignored) {}
        try { audio.stop(); audio.release(); } catch (Exception ignored) {}
        try { if (muxing) muxer.stop(); muxer.release(); } catch (Exception ignored) {}
        try { projection.stop(); } catch (Exception ignored) {}
        muxing = false;
        if (failure != null) throw new Exception(failure);
    }
}
