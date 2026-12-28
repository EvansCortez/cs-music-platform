#pragma once

#include <juce_audio_basics/juce_audio_basics.h>
#include <juce_dsp/juce_dsp.h>
#include <cmath>

class CSMusicSynthSound : public juce::SynthesiserSound
{
public:
    bool appliesToNote(int) override { return true; }
    bool appliesToChannel(int) override { return true; }
};

/**
 * Polyphonic plugin-driven synth voice matching Session Studio's 4 waveforms
 * (Sine, Triangle, Sawtooth, Square), ADSR envelope, and resonant low-pass filter.
 */
class CSMusicSynthVoice : public juce::SynthesiserVoice
{
public:
    enum Waveform { Sine = 0, Triangle = 1, Saw = 2, Square = 3 };

    void prepare(double sampleRate, int samplesPerBlock)
    {
        juce::dsp::ProcessSpec spec;
        spec.sampleRate = sampleRate;
        spec.maximumBlockSize = static_cast<juce::uint32>(samplesPerBlock);
        spec.numChannels = 1;

        filter.prepare(spec);
        filter.setType(juce::dsp::StateVariableTPTFilterType::lowpass);
        adsr.setSampleRate(sampleRate);
        isPrepared = true;
    }

    void updateParameters(int waveIndex, float cutoffHz, float resonance,
                          float attackSec, float releaseSec, float masterGain)
    {
        waveform = static_cast<Waveform>(juce::jlimit(0, 3, waveIndex));
        filter.setCutoffFrequency(juce::jlimit(80.0f, 18000.0f, cutoffHz));
        filter.setResonance(juce::jlimit(0.5f, 10.0f, resonance));
        adsrParams.attack = juce::jlimit(0.002f, 2.0f, attackSec);
        adsrParams.decay = 0.08f;
        adsrParams.sustain = 0.8f;
        adsrParams.release = juce::jlimit(0.01f, 3.0f, releaseSec);
        adsr.setParameters(adsrParams);
        gain = juce::jlimit(0.0f, 1.0f, masterGain);
    }

    bool canPlaySound(juce::SynthesiserSound* sound) override
    {
        return dynamic_cast<CSMusicSynthSound*>(sound) != nullptr;
    }

    void startNote(int midiNoteNumber, float velocity,
                   juce::SynthesiserSound*, int) override
    {
        phase = 0.0;
        const double freq = juce::MidiMessage::getMidiNoteInHertz(midiNoteNumber);
        phaseDelta = freq / getSampleRate();
        noteVelocity = velocity;
        filter.reset();
        adsr.noteOn();
    }

    void stopNote(float, bool allowTailOff) override
    {
        adsr.noteOff();
        if (!allowTailOff || !adsr.isActive())
            clearCurrentNote();
    }

    void pitchWheelMoved(int) override {}
    void controllerMoved(int, int) override {}

    void renderNextBlock(juce::AudioBuffer<float>& outputBuffer,
                         int startSample, int numSamples) override
    {
        if (!isPrepared || !isVoiceActive())
            return;

        for (int sample = 0; sample < numSamples; ++sample)
        {
            const float env = adsr.getNextSample();
            const float raw = nextOscSample();
            const float filtered = filter.processSample(0, raw);
            const float out = filtered * env * noteVelocity * gain * 0.25f;

            for (int ch = 0; ch < outputBuffer.getNumChannels(); ++ch)
                outputBuffer.addSample(ch, startSample + sample, out);

            phase += phaseDelta;
            if (phase >= 1.0)
                phase -= 1.0;

            if (!adsr.isActive())
            {
                clearCurrentNote();
                break;
            }
        }
    }

private:
    float nextOscSample() const
    {
        const float p = static_cast<float>(phase);
        switch (waveform)
        {
            case Sine:
                return std::sin(p * juce::MathConstants<float>::twoPi);
            case Triangle:
                return 4.0f * std::abs(p - 0.5f) - 1.0f;
            case Saw:
                return 2.0f * p - 1.0f;
            case Square:
                return p < 0.5f ? 1.0f : -1.0f;
        }
        return 0.0f;
    }

    Waveform waveform = Sine;
    double phase = 0.0;
    double phaseDelta = 0.0;
    float noteVelocity = 0.0f;
    float gain = 0.7f;
    bool isPrepared = false;

    juce::ADSR adsr;
    juce::ADSR::Parameters adsrParams { 0.01f, 0.08f, 0.8f, 0.15f };
    juce::dsp::StateVariableTPTFilter<float> filter;
};
