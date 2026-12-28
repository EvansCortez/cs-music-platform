#pragma once

#include <juce_audio_processors/juce_audio_processors.h>
#include <atomic>
#include "SynthVoice.h"

/**
 * CS Music Platform Tier-3 JUCE/VST3/AU AudioProcessor prototype.
 * Provides an 8-voice plugin-driven synth and reads host DAW transport sync.
 */
class CSMusicSynthProcessor : public juce::AudioProcessor
{
public:
    CSMusicSynthProcessor();
    ~CSMusicSynthProcessor() override = default;

    void prepareToPlay(double sampleRate, int samplesPerBlock) override;
    void releaseResources() override {}
    void processBlock(juce::AudioBuffer<float>&, juce::MidiBuffer&) override;

    juce::AudioProcessorEditor* createEditor() override;
    bool hasEditor() const override { return true; }

    const juce::String getName() const override { return JucePlugin_Name; }
    bool acceptsMidi() const override { return true; }
    bool producesMidi() const override { return true; }
    bool isMidiEffect() const override { return false; }
    double getTailLengthSeconds() const override { return 0.5; }

    int getNumPrograms() override { return 1; }
    int getCurrentProgram() override { return 0; }
    void setCurrentProgram(int) override {}
    const juce::String getProgramName(int) override { return "Default"; }
    void changeProgramName(int, const juce::String&) override {}

    void getStateInformation(juce::MemoryBlock& destData) override;
    void setStateInformation(const void* data, int sizeInBytes) override;

    juce::AudioProcessorValueTreeState apvts;

    // Live DAW host sync state read on the audio thread and displayed in UI.
    std::atomic<double> hostBpm { 120.0 };
    std::atomic<double> hostPpqPosition { 0.0 };
    std::atomic<bool> hostIsPlaying { false };

private:
    static juce::AudioProcessorValueTreeState::ParameterLayout createParameterLayout();

    juce::Synthesiser synth;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(CSMusicSynthProcessor)
};
