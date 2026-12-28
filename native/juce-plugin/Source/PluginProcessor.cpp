#include "PluginProcessor.h"
#include "PluginEditor.h"

CSMusicSynthProcessor::CSMusicSynthProcessor()
    : AudioProcessor(BusesProperties().withOutput("Output", juce::AudioChannelSet::stereo(), true)),
      apvts(*this, nullptr, "PARAMETERS", createParameterLayout())
{
    for (int i = 0; i < 8; ++i)
        synth.addVoice(new CSMusicSynthVoice());
    synth.addSound(new CSMusicSynthSound());
}

juce::AudioProcessorValueTreeState::ParameterLayout CSMusicSynthProcessor::createParameterLayout()
{
    std::vector<std::unique_ptr<juce::RangedAudioParameter>> params;

    params.push_back(std::make_unique<juce::AudioParameterChoice>(
        "waveform", "Waveform", juce::StringArray { "Sine", "Triangle", "Saw", "Square" }, 0));
    params.push_back(std::make_unique<juce::AudioParameterFloat>(
        "cutoff", "Filter Cutoff",
        juce::NormalisableRange<float>(120.0f, 16000.0f, 1.0f, 0.35f), 4200.0f));
    params.push_back(std::make_unique<juce::AudioParameterFloat>(
        "resonance", "Resonance",
        juce::NormalisableRange<float>(0.5f, 8.0f, 0.05f), 1.0f));
    params.push_back(std::make_unique<juce::AudioParameterFloat>(
        "attack", "Attack",
        juce::NormalisableRange<float>(0.005f, 1.0f, 0.005f, 0.5f), 0.01f));
    params.push_back(std::make_unique<juce::AudioParameterFloat>(
        "release", "Release",
        juce::NormalisableRange<float>(0.01f, 2.0f, 0.01f, 0.5f), 0.15f));
    params.push_back(std::make_unique<juce::AudioParameterFloat>(
        "gain", "Gain",
        juce::NormalisableRange<float>(0.0f, 1.0f, 0.01f), 0.72f));

    return { params.begin(), params.end() };
}

void CSMusicSynthProcessor::prepareToPlay(double sampleRate, int samplesPerBlock)
{
    synth.setCurrentPlaybackSampleRate(sampleRate);
    for (int i = 0; i < synth.getNumVoices(); ++i)
    {
        if (auto* voice = dynamic_cast<CSMusicSynthVoice*>(synth.getVoice(i)))
            voice->prepare(sampleRate, samplesPerBlock);
    }
}

void CSMusicSynthProcessor::processBlock(juce::AudioBuffer<float>& buffer,
                                         juce::MidiBuffer& midiMessages)
{
    juce::ScopedNoDenormals noDenormals;
    buffer.clear();

    // DAW Sync: read host tempo, PPQ position, and play state when hosted in a DAW.
    if (auto* playHead = getPlayHead())
    {
        if (auto pos = playHead->getPosition())
        {
            if (auto bpm = pos->getBpm())
                hostBpm.store(*bpm, std::memory_order_relaxed);
            if (auto ppq = pos->getPpqPosition())
                hostPpqPosition.store(*ppq, std::memory_order_relaxed);
            hostIsPlaying.store(pos->getIsPlaying(), std::memory_order_relaxed);
        }
    }

    const int wave = static_cast<int>(apvts.getRawParameterValue("waveform")->load());
    const float cutoff = apvts.getRawParameterValue("cutoff")->load();
    const float resonance = apvts.getRawParameterValue("resonance")->load();
    const float attack = apvts.getRawParameterValue("attack")->load();
    const float release = apvts.getRawParameterValue("release")->load();
    const float gain = apvts.getRawParameterValue("gain")->load();

    for (int i = 0; i < synth.getNumVoices(); ++i)
    {
        if (auto* voice = dynamic_cast<CSMusicSynthVoice*>(synth.getVoice(i)))
            voice->updateParameters(wave, cutoff, resonance, attack, release, gain);
    }

    synth.renderNextBlock(buffer, midiMessages, 0, buffer.getNumSamples());
}

void CSMusicSynthProcessor::getStateInformation(juce::MemoryBlock& destData)
{
    auto state = apvts.copyState();
    std::unique_ptr<juce::XmlElement> xml(state.createXml());
    copyXmlToBinary(*xml, destData);
}

void CSMusicSynthProcessor::setStateInformation(const void* data, int sizeInBytes)
{
    std::unique_ptr<juce::XmlElement> xml(getXmlFromBinary(data, sizeInBytes));
    if (xml && xml->hasTagName(apvts.state.getType()))
        apvts.replaceState(juce::ValueTree::fromXml(*xml));
}

juce::AudioProcessorEditor* CSMusicSynthProcessor::createEditor()
{
    return new CSMusicSynthEditor(*this);
}

juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter()
{
    return new CSMusicSynthProcessor();
}
