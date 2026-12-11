/* Freestanding GCC DSP. No libc, allocations or platform audio calls. */
#if !defined(__GNUC__) || defined(__clang__)
#error "Velorign requires GNU GCC, not Clang."
#endif

#define API __attribute__((visibility("default")))
#define LIMIT 0.05f

typedef struct {
    float prev, hp, lp;
    unsigned seen;
} State;

API unsigned pj_abi(void) { return 1; }
API unsigned pj_state_size(void) { return sizeof(State); }

API void pj_process(State *s, float *x, unsigned n, float highpass,
                    float lowpass, float gain, unsigned fade_frames) {
    for (unsigned i = 0; i < n; ++i) {
        float sample = x[i];
        if (!(sample >= -1.0f && sample <= 1.0f)) sample = 0.0f;
        s->hp = highpass * (s->hp + sample - s->prev);
        s->prev = sample;
        s->lp += lowpass * (s->hp - s->lp);
        float out = -gain * s->lp;
        if (out > LIMIT) out = LIMIT;
        if (out < -LIMIT) out = -LIMIT;
        if (s->seen < fade_frames) {
            out *= (float)s->seen / (float)fade_frames;
            ++s->seen;
        }
        x[i] = out;
    }
}
