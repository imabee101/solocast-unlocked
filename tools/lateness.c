/* How late does audio arrive, and how late does the reader wake up? One recording answers it for every
 * block size and safety margin at once.
 *
 *   lateness DEVICE SECONDS          (as root: it asks for the realtime priority PipeWire gets, RR 20)
 *
 * Wakes every 250 us. For each wake-up, writes to stdout: double planned time, double real time,
 * int64 frames the microphone has delivered so far. */
#define _GNU_SOURCE
#include <alsa/asoundlib.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <time.h>

#define STEP_NS 250000L
#define PERIOD 48 /* one 1 ms USB transfer, as in the driver */

struct wake { double planned, real; int64_t frames; };

static double seconds(struct timespec t) { return t.tv_sec + t.tv_nsec * 1e-9; }

int main(int argc, char **argv) {
    if (argc != 3) { fprintf(stderr, "usage: lateness DEVICE SECONDS\n"); return 1; }
    size_t count = (size_t)(atof(argv[2]) * 1e9 / STEP_NS);
    struct wake *log = calloc(count, sizeof *log);
    static char data[8192 * 6];
    snd_pcm_t *pcm;
    int e = snd_pcm_open(&pcm, argv[1], SND_PCM_STREAM_CAPTURE, SND_PCM_NONBLOCK);
    if (e < 0 || !log) { fprintf(stderr, "open: %s\n", snd_strerror(e)); return 1; }
    snd_pcm_hw_params_t *hw;
    snd_pcm_uframes_t period = PERIOD, buffer = 8160;
    snd_pcm_hw_params_alloca(&hw);
    snd_pcm_hw_params_any(pcm, hw);
    snd_pcm_hw_params_set_access(pcm, hw, SND_PCM_ACCESS_RW_INTERLEAVED);
    snd_pcm_hw_params_set_format(pcm, hw, SND_PCM_FORMAT_S24_3LE);
    snd_pcm_hw_params_set_channels(pcm, hw, 2);
    snd_pcm_hw_params_set_rate(pcm, hw, 48000, 0);
    snd_pcm_hw_params_set_period_size_near(pcm, hw, &period, 0);
    snd_pcm_hw_params_set_buffer_size_near(pcm, hw, &buffer);
    if ((e = snd_pcm_hw_params(pcm, hw)) < 0) { fprintf(stderr, "parameters: %s\n", snd_strerror(e)); return 1; }

    struct sched_param priority = {.sched_priority = 20};
    if (sched_setscheduler(0, SCHED_RR, &priority)) fprintf(stderr, "warning: no realtime priority\n");
    mlockall(MCL_CURRENT | MCL_FUTURE);
    snd_pcm_start(pcm);

    struct timespec next, now;
    int64_t frames = 0;
    clock_gettime(CLOCK_MONOTONIC, &next);
    for (size_t i = 0; i < count; i++) {
        next.tv_nsec += STEP_NS;
        if (next.tv_nsec >= 1000000000L) { next.tv_nsec -= 1000000000L; next.tv_sec++; }
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next, NULL);
        clock_gettime(CLOCK_MONOTONIC, &now);
        snd_pcm_sframes_t n = snd_pcm_readi(pcm, data, sizeof data / 6);
        if (n > 0) frames += n;
        else if (n != -EAGAIN && n != 0) {
            fprintf(stderr, "read: %s\n", snd_strerror((int)n));
            return 2;
        }
        log[i] = (struct wake){seconds(next), seconds(now), frames};
    }
    return fwrite(log, sizeof *log, count, stdout) == count ? 0 : 1;
}
