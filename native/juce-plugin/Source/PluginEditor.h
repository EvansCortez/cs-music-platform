#pragma once

#include <juce_gui_basics/juce_gui_basics.h>
#include "PluginProcessor.h"

class CSMusicSynthEditor : public juce::AudioProcessorEditor, private juce::Timer
{
public:
    explicit CSMusicSynthEditor(CSMusicSynthProcessor&);
    ~CSMusicSynthEditor() override = default;

    void paint(juce::Graphics&) override;
    void resized() override;

private:
    void timerCallback() override;

    CSMusicSynthProcessor& processor;

    juce::Label titleLabel;
    juce::Label syncLabel;
    juce::ComboBox waveformBox;
    juce::Slider cutoffSlider, resonanceSlider, attackSlider, releaseSlider, gainSlider;

    std::unique_ptr<juce::AudioProcessorValueTreeState::ComboBoxAttachment> waveformAttach;
    std::unique_ptr<juce::AudioProcessorValueTreeState::SliderAttachment> cutoffAttach;
    std::unique_ptr<juce::AudioProcessorValueTreeState::SliderAttachment> resonanceAttach;
    std::unique_ptr<juce::AudioProcessorValueTreeState::SliderAttachment> attackAttach;
    std::unique_ptr<juce::AudioProcessorValueTreeState::SliderAttachment> releaseAttach;
    std::unique_ptr<juce::AudioProcessorValueTreeState::SliderAttachment> gainAttach;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(CSMusicSynthEditor)
};
