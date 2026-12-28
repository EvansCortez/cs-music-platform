#include "PluginEditor.h"

CSMusicSynthEditor::CSMusicSynthEditor(CSMusicSynthProcessor& p)
    : AudioProcessorEditor(&p), processor(p)
{
    setSize(480, 260);

    titleLabel.setText("CS Music Synth (Tier 3 JUCE Prototype)", juce::dontSendNotification);
    titleLabel.setFont(juce::FontOptions(16.0f, juce::Font::bold));
    titleLabel.setColour(juce::Label::textColourId, juce::Colour(0xffeceef0));
    addAndMakeVisible(titleLabel);

    syncLabel.setText("DAW Sync: 120.0 BPM | Stopped", juce::dontSendNotification);
    syncLabel.setColour(juce::Label::textColourId, juce::Colour(0xff54cbb1));
    addAndMakeVisible(syncLabel);

    waveformBox.addItemList({ "Sine", "Triangle", "Saw", "Square" }, 1);
    addAndMakeVisible(waveformBox);

    auto configureSlider = [this](juce::Slider& s, const juce::String& suffix) {
        s.setSliderStyle(juce::Slider::RotaryHorizontalVerticalDrag);
        s.setTextBoxStyle(juce::Slider::TextBoxBelow, false, 70, 20);
        s.setTextValueSuffix(suffix);
        addAndMakeVisible(s);
    };

    configureSlider(cutoffSlider, " Hz");
    configureSlider(resonanceSlider, " Q");
    configureSlider(attackSlider, " s");
    configureSlider(releaseSlider, " s");
    configureSlider(gainSlider, "");

    waveformAttach = std::make_unique<juce::AudioProcessorValueTreeState::ComboBoxAttachment>(
        processor.apvts, "waveform", waveformBox);
    cutoffAttach = std::make_unique<juce::AudioProcessorValueTreeState::SliderAttachment>(
        processor.apvts, "cutoff", cutoffSlider);
    resonanceAttach = std::make_unique<juce::AudioProcessorValueTreeState::SliderAttachment>(
        processor.apvts, "resonance", resonanceSlider);
    attackAttach = std::make_unique<juce::AudioProcessorValueTreeState::SliderAttachment>(
        processor.apvts, "attack", attackSlider);
    releaseAttach = std::make_unique<juce::AudioProcessorValueTreeState::SliderAttachment>(
        processor.apvts, "release", releaseSlider);
    gainAttach = std::make_unique<juce::AudioProcessorValueTreeState::SliderAttachment>(
        processor.apvts, "gain", gainSlider);

    startTimerHz(15);
}

void CSMusicSynthEditor::paint(juce::Graphics& g)
{
    g.fillAll(juce::Colour(0xff151617));
}

void CSMusicSynthEditor::resized()
{
    auto area = getLocalBounds().reduced(16);
    auto header = area.removeFromTop(28);
    titleLabel.setBounds(header.removeFromLeft(280));
    waveformBox.setBounds(header);

    syncLabel.setBounds(area.removeFromTop(24));
    area.removeFromTop(8);

    const int knobW = area.getWidth() / 5;
    cutoffSlider.setBounds(area.removeFromLeft(knobW));
    resonanceSlider.setBounds(area.removeFromLeft(knobW));
    attackSlider.setBounds(area.removeFromLeft(knobW));
    releaseSlider.setBounds(area.removeFromLeft(knobW));
    gainSlider.setBounds(area);
}

void CSMusicSynthEditor::timerCallback()
{
    const double bpm = processor.hostBpm.load(std::memory_order_relaxed);
    const double ppq = processor.hostPpqPosition.load(std::memory_order_relaxed);
    const bool playing = processor.hostIsPlaying.load(std::memory_order_relaxed);

    syncLabel.setText(
        "DAW Sync: " + juce::String(bpm, 1) + " BPM | PPQ " + juce::String(ppq, 2) +
            (playing ? " | Playing" : " | Stopped"),
        juce::dontSendNotification);
}
