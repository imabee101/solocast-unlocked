/* Raw ALSA capture with arrival times, for the self-test and the delay measurement.
 *
 *   capture DEVICE RATE PERIOD_FRAMES
 *
 * For every period, writes to stdout: double arrival time (CLOCK_MONOTONIC), int32 frame count,
 * then the frames as S24_3LE stereo. Problems go to stderr: "xrun" for lost audio, "gone" for unplugged. */
#include <alsa/asoundlib.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

static int fail(const char *what, int error) {
    fprintf(stderr, "%s: %s\n", what, snd_strerror(error));
    return 1;
}

int main(int argc, char **argv) {
    if (argc != 4) {
        fprintf(stderr, "usage: capture DEVICE RATE PERIOD_FRAMES\n");
        return 1;
    }
    unsigned rate = (unsigned)atoi(argv[2]);
    snd_pcm_uframes_t period = (snd_pcm_uframes_t)atoi(argv[3]), buffer = period * 64;
    snd_pcm_t *pcm;
    snd_pcm_hw_params_t *hw;
    int e;

    if ((e = snd_pcm_open(&pcm, argv[1], SND_PCM_STREAM_CAPTURE, 0)) < 0) return fail("open", e);
    snd_pcm_hw_params_alloca(&hw);
    snd_pcm_hw_params_any(pcm, hw);
    snd_pcm_hw_params_set_access(pcm, hw, SND_PCM_ACCESS_RW_INTERLEAVED);
    snd_pcm_hw_params_set_format(pcm, hw, SND_PCM_FORMAT_S24_3LE);
    snd_pcm_hw_params_set_channels(pcm, hw, 2);
    if ((e = snd_pcm_hw_params_set_rate(pcm, hw, rate, 0)) < 0) return fail("rate", e);
    snd_pcm_hw_params_set_period_size_near(pcm, hw, &period, 0);
    snd_pcm_hw_params_set_buffer_size_near(pcm, hw, &buffer);
    if ((e = snd_pcm_hw_params(pcm, hw)) < 0) return fail("parameters", e);

    char *data = malloc(period * 6);
    if (!data) return 1;
    for (;;) {
        snd_pcm_sframes_t n = snd_pcm_readi(pcm, data, period);
        if (n < 0) {
            if (n == -ENODEV || snd_pcm_recover(pcm, (int)n, 1) < 0) {
                fprintf(stderr, "gone\n");
                return 2;
            }
            fprintf(stderr, "xrun\n");
            continue;
        }
        struct timespec now;
        clock_gettime(CLOCK_MONOTONIC, &now);
        double seconds = now.tv_sec + now.tv_nsec * 1e-9;
        int frames = (int)n;
        if (fwrite(&seconds, 8, 1, stdout) != 1 || fwrite(&frames, 4, 1, stdout) != 1 ||
            fwrite(data, 6, (size_t)n, stdout) != (size_t)n || fflush(stdout))
            return 0; /* the reader closed the pipe */
    }
}
