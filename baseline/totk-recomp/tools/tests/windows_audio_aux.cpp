// Exercise the production audio HLE without opening an audio device or game.
#include "hle.h"
HleReg::HleReg(const char*, GuestFn) {}
void hle_sysevent_init(u64, bool) {}
void hle_sysevent_signal(u64) {}
#include "../../runtime/hle_audio.cpp"
#include <cassert>

int main() {
    constexpr int channels = 6, frames = 240, blocks = 5;
    alignas(16) u8 aux[128] = {};
    auto* mix = new Mix(); mix->nbuf = channels;
    u64 id = (u64)aux, mid = (u64)mix;
    g_mixes[mid] = mix;
    Ctx c{}; c.x[1] = id; c.x[2] = mid; c.x[5] = 128 + channels * frames * blocks * sizeof(s32);
    hle_audio_AddAuxSub(&c);
    s8 io[channels] = {0,1,2,3,4,5};
    c = {}; c.x[0] = id; c.x[1] = (u64)io; c.x[2] = (u64)io; c.x[3] = channels;
    hle_audio_SetAuxInputOutput(&c);
    auto& e = eff(id);
    c = {}; c.x[0] = id; hle_audio_GetAuxSampleCount(&c);
    assert(c.x[0] == channels * frames * blocks); // capacity is stable even when empty
    c = {}; c.x[0] = id; c.x[1] = 1; hle_audio_SetAuxEnabled(&c);
    assert(g_aux_mode == 1);
    std::vector<s32> samples(channels * frames + 2, 0x12345678);
    for (int pass = 0; pass < 16; ++pass) { // wrap both rings
        for (int ch = 0; ch < channels; ++ch)
            for (int i = 0; i < frames; ++i) mix->buf[ch][i] = (ch + 1) / 16.f;
        effect_run(e, mix, frames);
        c = {}; c.x[0] = id; c.x[1] = (u64)(samples.data()+1); c.x[2] = channels * frames;
        hle_audio_ReadAuxSendBuffer(&c); assert(c.x[0] == channels * frames);
        assert(samples.front() == 0x12345678 && samples.back() == 0x12345678);
        for (int ch = 0; ch < channels; ++ch)
            for (int i = 0; i < frames; ++i)
                assert(samples[1 + ch * frames + i] == (s32)((ch+1) / 16.f * 32767));
        c = {}; c.x[0] = id; c.x[1] = (u64)(samples.data()+1); c.x[2] = channels * frames;
        hle_audio_WriteAuxReturnBuffer(&c); assert(c.x[0] == channels * frames);
    }
    effect_run(e, mix, frames);
    for (int ch = 0; ch < channels; ++ch)
        assert(std::fabs(mix->buf[ch][0] - (ch+1) / 16.f) < .0001f);
    // A zero-length poll does not claim returned data or modify the destination.
    c = {}; c.x[0] = id; c.x[1] = (u64)samples.data(); hle_audio_ReadAuxSendBuffer(&c); assert(c.x[0] == 0);
    // SDK enable calls reset queued state, including repeated enable(true).
    c = {}; c.x[0] = id; c.x[1] = 1; hle_audio_SetAuxEnabled(&c);
    assert(e.send_r == e.send_w && e.ret_r == e.ret_w && !e.returned);
    c = {}; c.x[0] = id; hle_audio_GetAuxSampleCount(&c); assert(c.x[0] == channels * frames * blocks);
    // Full return rings accept only their free space, without overwriting unread data.
    std::vector<s32> full(e.ret.size() + 20, 8192);
    c = {}; c.x[0] = id; c.x[1] = (u64)full.data(); c.x[2] = full.size();
    hle_audio_WriteAuxReturnBuffer(&c); assert(c.x[0] == e.ret.size());
    c = {}; c.x[0] = id; c.x[1] = (u64)full.data(); c.x[2] = 20;
    hle_audio_WriteAuxReturnBuffer(&c); assert(c.x[0] == 0);
    c = {}; c.x[0] = id; c.x[1] = 1; hle_audio_SetAuxEnabled(&c);
    // Corrupt/saturated guest DSP samples preserve the dry block; healthy returns still work.
    full.assign(channels * frames, INT32_MIN);
    c = {}; c.x[0] = id; c.x[1] = (u64)full.data(); c.x[2] = full.size(); hle_audio_WriteAuxReturnBuffer(&c);
    for (int ch = 0; ch < channels; ++ch) std::fill_n(mix->buf[ch], frames, .25f);
    effect_run(e, mix, frames); assert(e.bad_returns == 1);
    for (int ch = 0; ch < channels; ++ch) assert(mix->buf[ch][0] == .25f);
    full.assign(channels * frames, 4096);
    c = {}; c.x[0] = id; c.x[1] = (u64)full.data(); c.x[2] = full.size(); hle_audio_WriteAuxReturnBuffer(&c);
    effect_run(e, mix, frames); assert(mix->buf[0][0] == .125f);
    puts("audio aux: capacity, planar channels, wrap, reset, bounded returns and recovery passed");
}
