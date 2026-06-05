// ================================================================
// Faust DelayVerb
// ================================================================
// Purpose:
//   Stereo delay + reverb effect intended to become a DAW plugin.
//
// Design:
//   - Stereo dry path
//   - Panned multi-tap delay return
//   - JPverb stereo reverb return
//   - Delay-to-reverb send for fused echo tails
//   - Input-driven ducking for safer vocal/instrument placement
//   - Soft output safety stage
//
// Input:  2 channels
// Output: 2 channels
// ================================================================

declare name        "Faust DelayVerb";
declare version     "0.1.0";
declare author      "xy + Codex";
declare license     "MIT";
declare description "Stereo delay and reverb processor with ducking and delay-to-reverb routing";

import("stdfaust.lib");

// ----------------------------------------------------------------
// UI controls
// ----------------------------------------------------------------

INPUT_GAIN_DB = hslider("Faust DelayVerb/[0] Input/Input Gain [unit:dB] [style:knob]", 0.0, -24.0, 12.0, 0.1) : si.smoo;
DRY_WET       = hslider("Faust DelayVerb/[0] Input/Dry Wet [unit:%] [style:knob]", 35.0, 0.0, 100.0, 1.0) * 0.01 : si.smoo;
OUTPUT_GAIN_DB = hslider("Faust DelayVerb/[0] Input/Output Gain [unit:dB] [style:knob]", -1.0, -24.0, 12.0, 0.1) : si.smoo;

DELAY_BYPASS  = checkbox("Faust DelayVerb/[1] Delay/Delay Bypass");
DELAY_LEVEL_DB = hslider("Faust DelayVerb/[1] Delay/Delay Level [unit:dB] [style:knob]", -9.0, -60.0, 6.0, 0.1) : si.smoo;
DELAY_TIME_MS = hslider("Faust DelayVerb/[1] Delay/Time [unit:ms] [style:knob]", 375.0, 40.0, 2000.0, 1.0) : si.smoo;
DELAY_SYNC    = checkbox("Faust DelayVerb/[1] Delay/Sync To Tempo");
DELAY_TEMPO_SOURCE = hslider("Faust DelayVerb/[1] Delay/Tempo Source [style:menu{'Host':0;'Tap':1;'Manual':2}]", 2.0, 0.0, 2.0, 1.0);
DELAY_HOST_BPM = hslider("Faust DelayVerb/[1] Delay/Host BPM [unit:BPM] [style:knob]", 120.0, 20.0, 300.0, 0.01) : si.smoo;
DELAY_TAP_BPM = hslider("Faust DelayVerb/[1] Delay/Tap BPM [unit:BPM] [style:knob]", 120.0, 20.0, 300.0, 0.01) : si.smoo;
DELAY_MANUAL_BPM = hslider("Faust DelayVerb/[1] Delay/Manual BPM [unit:BPM] [style:knob]", 120.0, 20.0, 300.0, 0.01) : si.smoo;
DELAY_SYNC_DIVISION = hslider("Faust DelayVerb/[1] Delay/Sync Division [style:menu{'1/1':0;'1/2':1;'1/4':2;'1/8':3;'1/8D':4;'1/8T':5;'1/16':6;'1/16D':7}]", 4.0, 0.0, 7.0, 1.0);
DELAY_FEEDBACK = hslider("Faust DelayVerb/[1] Delay/Repeats [unit:%] [style:knob]", 38.0, 0.0, 92.0, 1.0) * 0.01 : si.smoo;
DELAY_PINGPONG = checkbox("Faust DelayVerb/[1] Delay/Ping Pong");
DELAY_WIDTH   = hslider("Faust DelayVerb/[1] Delay/Width [unit:%] [style:knob]", 80.0, 0.0, 100.0, 1.0) * 0.01 : si.smoo;
DELAY_MOD_DEPTH_MS = hslider("Faust DelayVerb/[1] Delay/Mod Depth [unit:ms] [style:knob]", 2.0, 0.0, 18.0, 0.1) : si.smoo;
DELAY_MOD_RATE_HZ = hslider("Faust DelayVerb/[1] Delay/Mod Rate [unit:Hz] [style:knob]", 0.18, 0.01, 4.0, 0.01) : si.smoo;

TAP_A_TIME_MULT = hslider("Faust DelayVerb/[1] Delay/Tap A Time Mult [unit:x] [style:knob]", 1.0, 0.125, 4.0, 0.001) : si.smoo;
TAP_A_LEVEL_DB = hslider("Faust DelayVerb/[1] Delay/Tap A Level [unit:dB] [style:knob]", -3.0, -60.0, 6.0, 0.1) : si.smoo;
TAP_A_PAN = hslider("Faust DelayVerb/[1] Delay/Tap A Pan [unit:%] [style:knob]", -55.0, -100.0, 100.0, 1.0) * 0.01 : si.smoo;
TAP_A_LOWPASS_HZ = hslider("Faust DelayVerb/[1] Delay/Tap A Lowpass [unit:Hz] [style:knob]", 7200.0, 800.0, 18000.0, 1.0) : si.smoo;
TAP_A_REVERB_SEND = hslider("Faust DelayVerb/[1] Delay/Tap A Reverb Send [unit:%] [style:knob]", 25.0, 0.0, 100.0, 1.0) * 0.01 : si.smoo;

TAP_B_TIME_MULT = hslider("Faust DelayVerb/[1] Delay/Tap B Time Mult [unit:x] [style:knob]", 1.5, 0.125, 4.0, 0.001) : si.smoo;
TAP_B_LEVEL_DB = hslider("Faust DelayVerb/[1] Delay/Tap B Level [unit:dB] [style:knob]", -5.5, -60.0, 6.0, 0.1) : si.smoo;
TAP_B_PAN = hslider("Faust DelayVerb/[1] Delay/Tap B Pan [unit:%] [style:knob]", 55.0, -100.0, 100.0, 1.0) * 0.01 : si.smoo;
TAP_B_LOWPASS_HZ = hslider("Faust DelayVerb/[1] Delay/Tap B Lowpass [unit:Hz] [style:knob]", 5200.0, 800.0, 18000.0, 1.0) : si.smoo;
TAP_B_REVERB_SEND = hslider("Faust DelayVerb/[1] Delay/Tap B Reverb Send [unit:%] [style:knob]", 45.0, 0.0, 100.0, 1.0) * 0.01 : si.smoo;

COLOR_HP_HZ   = hslider("Faust DelayVerb/[2] Tone/Wet Highpass [unit:Hz] [style:knob]", 120.0, 20.0, 1000.0, 1.0) : si.smoo;
COLOR_LP_HZ   = hslider("Faust DelayVerb/[2] Tone/Wet Lowpass [unit:Hz] [style:knob]", 5600.0, 800.0, 18000.0, 1.0) : si.smoo;
TONE_LOW_DB   = hslider("Faust DelayVerb/[2] Tone/Reverb Low Tone [unit:dB] [style:knob]", 0.0, -12.0, 6.0, 0.1) : si.smoo;
TONE_HIGH_DB  = hslider("Faust DelayVerb/[2] Tone/Reverb High Tone [unit:dB] [style:knob]", -3.0, -18.0, 6.0, 0.1) : si.smoo;

REVERB_BYPASS = checkbox("Faust DelayVerb/[3] Reverb/Reverb Bypass");
REVERB_MODE = hslider("Faust DelayVerb/[3] Reverb/Mode [style:menu{'Room':0;'Chamber':1;'Plate':2;'Hall':3;'Space':4}]", 2.0, 0.0, 4.0, 1.0);
REVERB_COLOR = hslider("Faust DelayVerb/[3] Reverb/Color [style:menu{'Clean':0;'Vintage':1;'Dark':2;'Dirty':3}]", 1.0, 0.0, 3.0, 1.0);
REVERB_LEVEL_DB = hslider("Faust DelayVerb/[3] Reverb/Reverb Level [unit:dB] [style:knob]", -8.0, -60.0, 6.0, 0.1) : si.smoo;
REVERB_TIME_S = hslider("Faust DelayVerb/[3] Reverb/Time [unit:s] [style:knob]", 2.6, 0.2, 12.0, 0.01) : si.smoo;
REVERB_SIZE   = hslider("Faust DelayVerb/[3] Reverb/Size [unit:%] [style:knob]", 72.0, 5.0, 100.0, 1.0) * 0.01 : si.smoo;
REVERB_DAMP   = hslider("Faust DelayVerb/[3] Reverb/Damping [unit:%] [style:knob]", 42.0, 0.0, 100.0, 1.0) * 0.01 : si.smoo;
REVERB_DIFFUSION = hslider("Faust DelayVerb/[3] Reverb/Diffusion [unit:%] [style:knob]", 82.0, 20.0, 100.0, 1.0) * 0.01 : si.smoo;
REVERB_MOD_DEPTH = hslider("Faust DelayVerb/[3] Reverb/Mod Depth [unit:%] [style:knob]", 16.0, 0.0, 100.0, 1.0) * 0.01 : si.smoo;
REVERB_MOD_RATE_HZ = hslider("Faust DelayVerb/[3] Reverb/Mod Rate [unit:Hz] [style:knob]", 0.31, 0.01, 2.0, 0.01) : si.smoo;
REVERB_PREDELAY_MS = hslider("Faust DelayVerb/[3] Reverb/Predelay [unit:ms] [style:knob]", 18.0, 0.0, 250.0, 1.0) : si.smoo;
DELAY_TO_REVERB = hslider("Faust DelayVerb/[3] Reverb/Delay To Reverb [unit:%] [style:knob]", 35.0, 0.0, 100.0, 1.0) * 0.01 : si.smoo;

DUCKING_DB    = hslider("Faust DelayVerb/[4] Dynamics/Wet Ducking [unit:dB] [style:knob]", 6.0, 0.0, 18.0, 0.1) : si.smoo;
DUCK_THRESHOLD_DB = hslider("Faust DelayVerb/[4] Dynamics/Duck Threshold [unit:dB] [style:knob]", -24.0, -60.0, 0.0, 0.1) : si.smoo;
SAFETY_DRIVE  = hslider("Faust DelayVerb/[4] Dynamics/Safety Drive [style:knob]", 1.15, 0.5, 3.0, 0.01) : si.smoo;

// ----------------------------------------------------------------
// Utilities
// ----------------------------------------------------------------

db2lin(x) = pow(10.0, x / 20.0);
clamp01(x) = min(1.0, max(0.0, x));
mix(a, b, t) = a * (1.0 - t) + b * t;
ms2samp(ms) = ms * 0.001 * ma.SR;
stereoGain(g) = par(i, 2, *(g));
pickL = _,!;
pickR = !,_;
isChoice(x, n) = float(x == n);
REVERB_DUCK_RATIO = 0.60;

panL(p) = sqrt(1.0 - clamp01((p + 1.0) * 0.5));
panR(p) = sqrt(clamp01((p + 1.0) * 0.5));

softClip(x) = ma.tanh(x * SAFETY_DRIVE) / ma.tanh(SAFETY_DRIVE);
wetTone = par(i, 2, fi.highpass(1, COLOR_HP_HZ) : fi.lowpass(1, COLOR_LP_HZ));
predelay(ms) = de.fdelay(65536, ms2samp(ms)), de.fdelay(65536, ms2samp(ms));

inputLevelDB(l, r) = ((l * l + r * r) * 0.5 : si.smooth(exp(-1.0 / (0.012 * ma.SR))) : sqrt : max(ma.MIN) : ba.linear2db);
duckGain(l, r) = db2lin(0.0 - clamp01((inputLevelDB(l, r) - DUCK_THRESHOLD_DB) / 24.0) * DUCKING_DB);

delayTempoBPM = max(20.0,
    DELAY_HOST_BPM * isChoice(DELAY_TEMPO_SOURCE, 0.0)
  + DELAY_TAP_BPM * isChoice(DELAY_TEMPO_SOURCE, 1.0)
  + DELAY_MANUAL_BPM * isChoice(DELAY_TEMPO_SOURCE, 2.0));

delayDivisionBeats =
    4.0       * isChoice(DELAY_SYNC_DIVISION, 0.0)
  + 2.0       * isChoice(DELAY_SYNC_DIVISION, 1.0)
  + 1.0       * isChoice(DELAY_SYNC_DIVISION, 2.0)
  + 0.5       * isChoice(DELAY_SYNC_DIVISION, 3.0)
  + 0.75      * isChoice(DELAY_SYNC_DIVISION, 4.0)
  + (1.0/3.0) * isChoice(DELAY_SYNC_DIVISION, 5.0)
  + 0.25      * isChoice(DELAY_SYNC_DIVISION, 6.0)
  + 0.375     * isChoice(DELAY_SYNC_DIVISION, 7.0);

tempoDelayMs = (60000.0 / delayTempoBPM) * delayDivisionBeats;
baseDelayMs = min(2000.0, max(40.0, mix(DELAY_TIME_MS, tempoDelayMs, float(DELAY_SYNC != 0))));
maxTapDelayMs = 10000.0;

modeRoom = isChoice(REVERB_MODE, 0.0);
modeChamber = isChoice(REVERB_MODE, 1.0);
modePlate = isChoice(REVERB_MODE, 2.0);
modeHall = isChoice(REVERB_MODE, 3.0);
modeSpace = isChoice(REVERB_MODE, 4.0);

colorClean = isChoice(REVERB_COLOR, 0.0);
colorVintage = isChoice(REVERB_COLOR, 1.0);
colorDark = isChoice(REVERB_COLOR, 2.0);
colorDirty = isChoice(REVERB_COLOR, 3.0);

reverbModeTimeMult = 0.42 * modeRoom
                   + 0.72 * modeChamber
                   + 0.95 * modePlate
                   + 1.35 * modeHall
                   + 2.15 * modeSpace;

reverbModeSizeMin = 0.25 * modeRoom
                  + 0.45 * modeChamber
                  + 0.55 * modePlate
                  + 0.85 * modeHall
                  + 1.30 * modeSpace;

reverbModeSizeMax = 0.95 * modeRoom
                  + 1.35 * modeChamber
                  + 1.70 * modePlate
                  + 2.35 * modeHall
                  + 3.10 * modeSpace;

reverbModeDiffusion = 0.72 * modeRoom
                    + 0.80 * modeChamber
                    + 0.90 * modePlate
                    + 0.86 * modeHall
                    + 0.96 * modeSpace;

reverbModePredelayMs = 4.0 * modeRoom
                     + 12.0 * modeChamber
                     + 18.0 * modePlate
                     + 28.0 * modeHall
                     + 45.0 * modeSpace;

reverbModeModMult = 0.45 * modeRoom
                  + 0.70 * modeChamber
                  + 1.00 * modePlate
                  + 1.20 * modeHall
                  + 1.75 * modeSpace;

reverbColorLowpassHz = 18000.0 * colorClean
                     + 9800.0 * colorVintage
                     + 5200.0 * colorDark
                     + 7600.0 * colorDirty;

reverbColorHighpassHz = 35.0 * colorClean
                      + 55.0 * colorVintage
                      + 115.0 * colorDark
                      + 85.0 * colorDirty;

reverbColorHighMult = 1.00 * colorClean
                    + 0.72 * colorVintage
                    + 0.48 * colorDark
                    + 0.62 * colorDirty;

reverbColorLowMult = 1.00 * colorClean
                   + 1.06 * colorVintage
                   + 1.18 * colorDark
                   + 0.96 * colorDirty;

reverbColorModMult = 0.70 * colorClean
                   + 1.15 * colorVintage
                   + 0.85 * colorDark
                   + 1.45 * colorDirty;

reverbColorSaturation(x) = mix(x, ma.tanh(x * 2.2) / ma.tanh(2.2), colorDirty * 0.48);

// ----------------------------------------------------------------
// Delay
// ----------------------------------------------------------------

repeatPan(pan, n) = mix(normalPan, pingPan, float(DELAY_PINGPONG != 0))
with {
    flip = 1.0 - 2.0 * float((n % 2) == 0);
    normalPan = pan * DELAY_WIDTH;
    pingPan = pan * flip * DELAY_WIDTH;
};

delayRepeat(timeMult, pan, lpHz, n, x) = x
    : de.fdelay(2097152, ms2samp(min(maxTapDelayMs, baseDelayMs * timeMult * n)) + mod)
    : fi.lowpass(1, lpHz)
    : *(pow(DELAY_FEEDBACK, n - 1.0))
    <: *(panL(repeatPan(pan, n))), *(panR(repeatPan(pan, n)))
with {
    mod = ms2samp(DELAY_MOD_DEPTH_MS) * os.oscrs(DELAY_MOD_RATE_HZ + n * 0.017);
};

tapTrain(timeMult, pan, lpHz, x) = x <:
    delayRepeat(timeMult, pan, lpHz, 1.0, _),
    delayRepeat(timeMult, pan, lpHz, 2.0, _),
    delayRepeat(timeMult, pan, lpHz, 3.0, _),
    delayRepeat(timeMult, pan, lpHz, 4.0, _),
    delayRepeat(timeMult, pan, lpHz, 5.0, _)
    :> _,_;

tapAProc(x) = x : tapTrain(TAP_A_TIME_MULT, TAP_A_PAN, TAP_A_LOWPASS_HZ) : stereoGain(db2lin(TAP_A_LEVEL_DB));
tapBProc(x) = x : tapTrain(TAP_B_TIME_MULT, TAP_B_PAN, TAP_B_LOWPASS_HZ) : stereoGain(db2lin(TAP_B_LEVEL_DB));
tapAReverbSendProc(x) = x : tapAProc : stereoGain(TAP_A_REVERB_SEND);
tapBReverbSendProc(x) = x : tapBProc : stereoGain(TAP_B_REVERB_SEND);

delayCore(x) = x <: tapAProc(_), tapBProc(_) :> _,_;
delayReverbSendCore(x) = x <: tapAReverbSendProc(_), tapBReverbSendProc(_) :> _,_;

delayReturnProc(l, r) = (mid : delayCore : wetTone : stereoGain(delayGain * delayOn))
with {
    mid = (l + r) * 0.5;
    delayGain = db2lin(DELAY_LEVEL_DB);
    delayOn = float(DELAY_BYPASS == 0);
};

delayReverbSendProc(l, r) = (mid : delayReverbSendCore : wetTone : stereoGain(delayGain * delayOn))
with {
    mid = (l + r) * 0.5;
    delayGain = db2lin(DELAY_LEVEL_DB);
    delayOn = float(DELAY_BYPASS == 0);
};

delayReturnL(l, r) = delayReturnProc(l, r) : pickL;
delayReturnR(l, r) = delayReturnProc(l, r) : pickR;
delayReverbSendL(l, r) = delayReverbSendProc(l, r) : pickL;
delayReverbSendR(l, r) = delayReverbSendProc(l, r) : pickR;

// ----------------------------------------------------------------
// Reverb
// ----------------------------------------------------------------

reverbFx(timeS, damp, sizeScale, diffusion, modDepth, modRate, lowMult, highMult) = predelay(reverbPredelay)
        : par(i, 2, fi.highpass(1, reverbColorHighpassHz))
        : re.jpverb(timeS, damp, sizeScale,
                    diffusion, modDepth, modRate,
                    lowMult, 1.0, highMult,
                    500.0, 5200.0)
        : par(i, 2, reverbColorSaturation)
        : par(i, 2, fi.lowpass(1, reverbColorLowpassHz))
        : par(i, 2, fi.peak_eq_cq(TONE_LOW_DB, 650.0, 0.7))
        : par(i, 2, fi.high_shelf(TONE_HIGH_DB + reverbColorShelfDB, 4200.0))
with {
    reverbPredelay = min(250.0, mix(reverbModePredelayMs, REVERB_PREDELAY_MS, 0.55));
    reverbColorShelfDB = 0.0 * colorClean
                       + -2.5 * colorVintage
                       + -6.0 * colorDark
                       + -3.0 * colorDirty;
};

reverbReturnProc(inL, inR, delayL, delayR) =
    (sendL, sendR)
    : reverbFx(reverbTime, reverbDamp, reverbSize, reverbDiffusion, reverbModDepth, reverbModRate, reverbLowMult, reverbHighMult)
    : wetTone
    : stereoGain(db2lin(REVERB_LEVEL_DB) * float(REVERB_BYPASS == 0))
with {
    sendL = inL + delayL * DELAY_TO_REVERB;
    sendR = inR + delayR * DELAY_TO_REVERB;
    reverbTime = min(12.0, max(0.2, REVERB_TIME_S * reverbModeTimeMult));
    reverbDamp = clamp01(REVERB_DAMP + 0.18 * colorDark + 0.08 * colorVintage);
    reverbSize = mix(reverbModeSizeMin, reverbModeSizeMax, REVERB_SIZE);
    reverbDiffusion = clamp01(REVERB_DIFFUSION * reverbModeDiffusion);
    reverbModDepth = clamp01(REVERB_MOD_DEPTH * reverbModeModMult * reverbColorModMult);
    reverbModRate = REVERB_MOD_RATE_HZ * mix(1.0, 0.55, modeSpace);
    reverbLowMult = mix(1.15, 0.9, reverbDamp) * reverbColorLowMult;
    reverbHighMult = mix(0.55, 0.95, 1.0 - reverbDamp) * reverbColorHighMult;
};

reverbReturnL(inL, inR, delayL, delayR) = reverbReturnProc(inL, inR, delayL, delayR) : pickL;
reverbReturnR(inL, inR, delayL, delayR) = reverbReturnProc(inL, inR, delayL, delayR) : pickR;

// ----------------------------------------------------------------
// Main
// ----------------------------------------------------------------

effect(l, r) = outL, outR
with {
    inGain = db2lin(INPUT_GAIN_DB);
    dryL = l * inGain;
    dryR = r * inGain;

    delayL = delayReturnL(dryL, dryR);
    delayR = delayReturnR(dryL, dryR);
    delaySendL = delayReverbSendL(dryL, dryR);
    delaySendR = delayReverbSendR(dryL, dryR);
    revL = reverbReturnL(dryL, dryR, delaySendL, delaySendR);
    revR = reverbReturnR(dryL, dryR, delaySendL, delaySendR);

    delayDuck = duckGain(dryL, dryR);
    reverbDuck = mix(1.0, delayDuck, REVERB_DUCK_RATIO);
    wetL = delayL * delayDuck + revL * reverbDuck;
    wetR = delayR * delayDuck + revR * reverbDuck;

    mixedL = mix(dryL, wetL, DRY_WET) * db2lin(OUTPUT_GAIN_DB);
    mixedR = mix(dryR, wetR, DRY_WET) * db2lin(OUTPUT_GAIN_DB);

    outL = softClip(mixedL);
    outR = softClip(mixedR);
};

process = effect;
