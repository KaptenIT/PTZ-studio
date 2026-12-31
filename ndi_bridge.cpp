#include <Processing.NDI.Lib.h>
#include <vector>
#include <cstdint>
#include <new>

// Small C ABI for Python ctypes. The SDK owns the NDI sender;
// buffers remain valid for the duration of synchronous send calls.
extern "C" {
int bridge_init() { return NDIlib_initialize() ? 1 : 0; }
void bridge_shutdown() { NDIlib_destroy(); }

void* bridge_create(const char* name) {
    NDIlib_send_create_t cfg{};
    cfg.p_ndi_name = name;
    cfg.p_groups = nullptr;
    // RTSP is a live input; avoid adding a second pacing clock or
    // blocking FFmpeg's two output pipes on independently clocked sends.
    cfg.clock_video = false;
    cfg.clock_audio = false;
    return NDIlib_send_create(&cfg);
}
void bridge_destroy(void* sender) {
    if (sender) NDIlib_send_destroy(static_cast<NDIlib_send_instance_t>(sender));
}
int bridge_video(void* sender, unsigned char* pixels, int width, int height,
                 int fps_n, int fps_d) {
    if (!sender || !pixels || width <= 0 || height <= 0 || width % 2 ||
        fps_n <= 0 || fps_d <= 0) return 0;
    NDIlib_video_frame_v2_t frame{};
    frame.xres = width;
    frame.yres = height;
    frame.FourCC = NDIlib_FourCC_video_type_UYVY;
    frame.frame_rate_N = fps_n;
    frame.frame_rate_D = fps_d;
    frame.picture_aspect_ratio = float(width) / float(height);
    frame.frame_format_type = NDIlib_frame_format_type_progressive;
    frame.timecode = NDIlib_send_timecode_synthesize;
    frame.p_data = pixels;
    frame.line_stride_in_bytes = width * 2;
    NDIlib_send_send_video_v2(static_cast<NDIlib_send_instance_t>(sender), &frame);
    return 1;
}
int bridge_audio(void* sender, const float* samples, int count) {
    if (!sender || !samples || count <= 0 || count > 48000) return 0;
    try {
        // FFmpeg emits interleaved stereo float PCM. NDI expects planar.
        std::vector<float> planar(2 * count);
        for (int i = 0; i < count; ++i) {
            planar[i] = samples[2*i];
            planar[count+i] = samples[2*i+1];
        }
        NDIlib_audio_frame_v2_t frame{};
        frame.sample_rate = 48000;
        frame.no_channels = 2;
        frame.no_samples = count;
        frame.timecode = NDIlib_send_timecode_synthesize;
        frame.p_data = planar.data();
        frame.channel_stride_in_bytes = count * sizeof(float);
        NDIlib_send_send_audio_v2(static_cast<NDIlib_send_instance_t>(sender), &frame);
        return 1;
    } catch (...) { return 0; }
}
}
