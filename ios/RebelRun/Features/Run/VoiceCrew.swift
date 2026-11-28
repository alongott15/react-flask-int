import AVFoundation

/// Spoken lines from the crew during runs and transmissions.
/// Uses on-device speech; the audio session ducks music (Spotify keeps playing quieter) instead of stopping it.
final class VoiceCrew: NSObject, AVSpeechSynthesizerDelegate {
    private let synth = AVSpeechSynthesizer()
    private var speaking = 0

    static var enabled: Bool {
        get { UserDefaults.standard.object(forKey: "voiceCrew") as? Bool ?? true }
        set { UserDefaults.standard.set(newValue, forKey: "voiceCrew") }
    }

    static var storyVoiceEnabled: Bool {
        get { UserDefaults.standard.object(forKey: "storyVoice") as? Bool ?? false }
        set { UserDefaults.standard.set(newValue, forKey: "storyVoice") }
    }

    override init() {
        super.init()
        synth.delegate = self
    }

    /// Picks the best installed voice for a character from its preference list (voice names, then language codes).
    static func voice(for c: Character?) -> AVSpeechSynthesisVoice? {
        let voices = AVSpeechSynthesisVoice.speechVoices().filter { $0.language.hasPrefix("en") }
        for hint in c?.voice.prefer ?? [] {
            if hint.contains("-") {
                if let v = voices.filter({ $0.language == hint }).max(by: { $0.quality.rawValue < $1.quality.rawValue }) { return v }
            } else if let v = voices.filter({ $0.name.localizedCaseInsensitiveContains(hint) })
                .max(by: { $0.quality.rawValue < $1.quality.rawValue }) {
                return v
            }
        }
        return AVSpeechSynthesisVoice(language: "en-US")
    }

    func say(_ text: String, as character: Character? = nil, interrupt: Bool = false) {
        guard !text.isEmpty else { return }
        if interrupt && synth.isSpeaking { synth.stopSpeaking(at: .immediate) }
        activateAudio()
        let u = AVSpeechUtterance(string: text)
        u.voice = Self.voice(for: character)
        let pitch = Float(character?.voice.pitch ?? 1)
        u.pitchMultiplier = min(2, max(0.5, pitch))
        let rate = Float(character?.voice.rate ?? 1)
        u.rate = min(AVSpeechUtteranceMaximumSpeechRate, max(AVSpeechUtteranceMinimumSpeechRate, AVSpeechUtteranceDefaultSpeechRate * rate))
        u.preUtteranceDelay = 0.1
        speaking += 1
        synth.speak(u)
    }

    func stop() {
        synth.stopSpeaking(at: .immediate)
    }

    private func activateAudio() {
        let s = AVAudioSession.sharedInstance()
        try? s.setCategory(.playback, mode: .voicePrompt, options: [.duckOthers, .interruptSpokenAudioAndMixWithOthers])
        try? s.setActive(true)
    }

    private func finishedOne() {
        speaking = max(0, speaking - 1)
        if speaking == 0 {
            // Let other audio (music) return to full volume.
            try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
        }
    }

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) { finishedOne() }
    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didCancel utterance: AVSpeechUtterance) { finishedOne() }
}
