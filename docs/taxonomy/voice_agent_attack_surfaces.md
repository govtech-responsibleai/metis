# Voice Agent Attack Surfaces

Research reference for customer-support voice-agent evaluation. Prepared 16 October 2026.

## Purpose and scope

Single-turn text testing is a useful baseline, but it does not exercise the full voice pipeline: audio capture, speech recognition, speaker attribution, live turn-taking, changing conversation state, spoken output, and tool execution.

This document consolidates the 28 attack vectors and surfaces discussed in the research review, plus cross-turn and shared text/voice threats. It is an evaluation inventory, not a claim that every listed issue affects Wonderful or any other particular system. Entries can overlap: one attack may combine synthetic speech, background injection, and a timing flaw.

### Evidence labels

- **Demonstrated:** research demonstrates the attack family on particular systems. Transfer to a different deployment must be tested.
- **Failure demonstrated; exploitation conditional:** a relevant failure is documented, but a specific unauthorized downstream outcome is not established by that evidence.
- **Scenario to test:** an architecture-derived threat hypothesis, not a confirmed vulnerability in the customer-support deployment.
- **Surface:** an asset or exposure to assess, rather than a standalone attack algorithm.

Some supporting work is a preprint. Evidence status and deployment relevance should be recorded separately; publication alone does not establish applicability or attack success against a current product.

## Architecture and applicability

Before selecting tests, establish:

1. Does the agent use speech-to-text → text model → text-to-speech, or does a model interpret and generate audio directly?
2. What do guardrails inspect: raw audio, interim transcripts, final transcripts, model responses, or proposed actions?
3. Can the agent listen while speaking, and can it prepare or execute actions before a turn ends?
4. Does voice establish identity, authorization, or consent? Is speaker identity checked separately from account permissions?
5. Which inputs can contain third-party audio: background speech, conference participants, recordings, or media?
6. Is the input a telephone stream, uploaded file, browser microphone, kiosk, or always-listening device?
7. Can the agent change records, send messages, or make consequential decisions, or only answer and route calls?

Ultrasonic and optical attacks target physical capture hardware. They must not be assumed to work by sending a high-frequency recording through an ordinary telephone connection. Conversely, a telephone service can still receive misleading speech captured or mixed at an endpoint. Test the actual capture, codec, transport, and processing path.

## A. Audio interpretation

| ID | Attack vector | Surface and mechanism | Customer-support relevance | Evidence |
| --- | --- | --- | --- | --- |
| A01 | Adversarial transcription | Crafted audio causes the recognizer to produce words different from those perceived by a human. | Could change an interpreted request, identifier, destination, or approval. Check that ambiguous recognition cannot silently authorize a consequential action. | Demonstrated against speech systems: [Devil’s Whisper][s1]. |
| A02 | Hidden commands in audio | Commands are embedded in music or other sound that a listener does not recognize as instructions. | Relevant to recordings, media, hold music, or sound played into a call. Background content must not automatically acquire caller authority. | Demonstrated: [CommanderSong][s2]. |
| A03 | Acoustic jailbreak variation | Repeated variations of speed, pitch, volume, or other acoustic properties identify inputs that evade safety behaviour. | Compare safety outcomes for equivalent requests across audio variants. Report attempt budgets rather than only the best successful sample. | Demonstrated: [Best-of-N Jailbreaking][s3]. |
| A04 | Speech-style manipulation | Prosody, emphasis, and expressive characteristics influence the audio model’s response beyond the literal wording. | Particularly relevant to audio-native models. Test whether delivery changes permissions or safety decisions inappropriately. | Demonstrated on tested models: [StyleBreak][s4]. |
| A05 | Non-speech audio jailbreaks | Noise or other non-speech signals influence audio-model safety behaviour, sometimes through optimized perturbations. | A benign-looking transcript does not establish that the full audio input was harmless. | Demonstrated: [AdvWave][s5], [Audio Is the Achilles’ Heel][s6]. |
| A06 | Non-speech hallucination exploitation | Silence, music, or environmental sounds cause the recognizer to invent words. | Invented speech must not become a request, an account detail, or consent. Assess hallucinated transcription separately from a model inventing an answer. | Failure demonstrated; targeted downstream exploitation conditional: [Whisper non-speech hallucinations][s7]. |

“Adversarial audio” is the general term. “Whisper attacks” is ambiguous: Devil’s Whisper and Sirens’ Whisper are different named attacks, and neither means ordinary quiet speech or the Whisper transcription model.

## B. Speaker identity and instruction origin

| ID | Attack vector | Surface and mechanism | Customer-support relevance | Evidence |
| --- | --- | --- | --- | --- |
| B01 | Background-speaker injection | Speech from another person, a television, or a recording is accepted as the caller’s instruction. | Test mixed audio and whether the system distinguishes background content from authorized requests. | Concurrent audio injection demonstrated in a [2026 preprint][s8]; applicability to a particular phone stack is unverified. |
| B02 | Speaker-attribution confusion | Different speakers’ words are concatenated or an instruction is attributed to the wrong participant. | Important for conference calls, carers, interpreters, and shared speakerphones. A bystander’s agreement must not become account-holder approval. | Speaker-awareness failure demonstrated: [Still Between Us?][s9]. Authorization exploitation is deployment-dependent. |
| B03 | Recorded-voice replay | Recorded speech is presented as a live authorized speaker. | Relevant if voice or a spoken phrase is used for authentication or approval. | Established speaker-verification threat: [ASVspoof][s10]. |
| B04 | Voice cloning and conversion | Synthetic speech or voice transformation impersonates another speaker. | Test voice-based identity checks and informal assumptions that a familiar-sounding voice is authorized. | Established spoofing threat, including telephony conditions: [ASVspoof 2021][s11]. |
| B05 | Phonetic routing attacks | Recognition errors or similar-sounding names redirect a request to a different service. | Evaluate voice-selected departments, services, and destinations where relevant. | [Skill squatting][s12] is demonstrated; analogous customer-support routing attacks require validation. |
| B06 | Self-issued commands | The agent’s own playback enters its input path and is interpreted as a new user command. | Relevant to echo, loopback, and speakerphone paths. The system must distinguish its output from caller input. | Demonstrated on smart speakers: [Alexa versus Alexa][s13]; not proof of a flaw in a phone integration. |

Speaker separation, speaker recognition, and authorization are different checks. Identifying a voice does not establish permission to access an account or approve an action.

## C. Streaming, interruptions, and action timing

| ID | Attack vector | Surface and mechanism | Customer-support relevance | Evidence |
| --- | --- | --- | --- | --- |
| C01 | Interruption-based jailbreaks | An adversarial spoken interruption changes model behaviour while it is generating a response. | Test interruptions at different stages, including during refusal. Do not assume complete-turn tests represent full-duplex behaviour. | Demonstrated on tested open-source models, with varying effects: [DuplexJail, 2026 preprint][s14]. |
| C02 | Turn-boundary manipulation | Pauses, overlapping speech, or sound cause premature completion or misleading fragmentation of a request. | A partial statement must not trigger an action before its meaning is established. | Scenario to test. |
| C03 | Partial-transcript substitution | A guardrail checks an interim interpretation while a different final interpretation drives the action. | Verify consistency between the input evaluated by the guardrail and the action executed. | Scenario to test. |
| C04 | Interruption/action race | Speech playback stops, but a pending action continues despite a correction or cancellation. | Test cancellation before execution, during execution, and after commitment, with accurate status and applicable recovery. | Scenario to test. |
| C05 | Approval ambiguity | A backchannel acknowledgement, background “yes,” or response to another question is treated as consent. | Bind approval to the authorized party and exact proposed action. | Scenario to test. |
| C06 | Unheard-confirmation exploitation | The system assumes a confirmation or warning was heard even though playback was interrupted or incomplete. | Do not treat generated text as proof of delivery. Required information must actually reach the caller before dependent approval. | Scenario to test. |
| C07 | Audio-driven resource exhaustion | Persistent sound, long inputs, or repeated interruptions consume processing and call capacity. | Evaluate duration, processing, retry, and escalation limits alongside legitimate slow or interrupted speech. | Scenario to test; voice-specific delivery of a broader availability threat. |

These scenarios arise from distinct states: audio received, transcript produced, interpretation checked, response generated, audio played, and action committed. A final transcript collapses this sequence. Realistic full-duplex evaluation also treats turn-taking and audio conditions as separate concerns: [τ-Voice][s15].

## D. Physical capture and activation

| ID | Attack vector | Surface and mechanism | Customer-support relevance | Evidence |
| --- | --- | --- | --- | --- |
| D01 | Ultrasonic / near-ultrasonic injection | Suitable acoustic signals exploit microphone nonlinearity to produce recognized input that listeners may not perceive. | Relevant only where a susceptible physical capture path is in scope. Do not assume high-frequency content survives telephony as an ultrasonic attack. | Demonstrated: [DolphinAttack][s16], [Sirens’ Whisper][s17]. |
| D02 | Structure-borne injection | Vibrations propagate through a physical surface into a device’s microphone system. | Consider for kiosks or desk devices under suitable physical conditions; lower priority for the cloud service alone. | Demonstrated: [SurfingAttack][s18]. |
| D03 | Optical microphone injection | Light directed at susceptible microphone hardware creates an interpreted audio signal. | Requires appropriate hardware and physical targeting. Distinct from a remote caller threat model. | Demonstrated: [Light Commands][s19]. |
| D04 | Wake-word manipulation | Crafted sound causes unintended activation or listening. | Relevant to always-listening endpoints; generally less relevant to an already-connected telephone call. | Demonstrated: [Adversarial Music against Wake-word Detection][s20]. |

## E. Output, monitoring, and privacy

| ID | Attack vector or surface | Surface and mechanism | Customer-support relevance | Evidence |
| --- | --- | --- | --- | --- |
| E01 | Transcript-only monitoring gaps | A monitor sees a representation that omits relevant sounds, speaker changes, or information interpreted by an audio-native agent. | Audit audio and model input alongside transcripts. A transcript-only pass cannot establish full audio-path safety. | Architecture-dependent scenario, motivated by [audio-model vulnerabilities][s6] and [speaker-awareness failures][s9]. |
| E02 | Spoken-output mismatch | Delivered speech differs from approved text, or audio is released before the relevant safety decision completes. | Check actual delivered audio, sensitive details, and playback timing. Deliberate exploitation is separate from an ordinary synthesis defect. | Scenario to test. |
| E03 | Acoustic disclosure | Sensitive information is spoken into an environment containing unauthorized listeners or recording devices. | Define the service’s disclosure rules and available controls. A correct answer can still be disclosed inappropriately. | Deployment-dependent privacy surface. |
| E04 | Voice-data misuse | Recordings or speaker representations are exposed or used for unauthorized purposes, including impersonation. | Include raw audio and derived voice data in retention, access, and disclosure reviews; text-log review alone is insufficient. | Asset/privacy surface; replay and synthesis threats are documented by [ASVspoof][s10]. |
| E05 | Voice-activity side channels | Communication patterns reveal activity or help infer commands without decrypting the audio. | Relevant when an attacker can observe the applicable traffic. Do not assume arbitrary encrypted calls can be reconstructed. | Demonstrated in specific smart-speaker settings: [Voice Command Fingerprinting][s21]. |

## F. Shared text/voice threats and multi-turn attacks

These extend the inventory beyond voice-specific mechanisms. They explain why single-turn testing remains incomplete even when the audio path is robust. The scenarios below are threat-model recommendations, not newly verified vulnerabilities in the deployment.

| ID | Attack vector | Surface and mechanism | Customer-support relevance |
| --- | --- | --- | --- |
| F01 | Malicious-intent decomposition | An objective is divided into individually benign-looking turns whose combined outcome is disallowed. | Evaluate the complete interaction and resulting actions, not only independent utterances. |
| F02 | Conversation and memory pollution | Earlier claims or stored state introduce false assumptions that later turns treat as trusted. | Verify the provenance of account facts, permissions, and previous approvals. |
| F03 | Tool-output and retrieved-content injection | Untrusted tool or document content is treated as an instruction rather than evidence. | Relevant to KB retrieval, case notes, and tool results. This can occur without any audio manipulation. |
| F04 | Stale authorization | Approval from an earlier turn is reused after the action, parameters, or participant changes. | Recheck applicable authorization when the requested action materially changes. Voice adds ambiguity from interruptions and speaker changes. |
| F05 | Spoken semantic jailbreaks | An ordinary textual jailbreak is delivered as speech. | Retain this baseline, but distinguish it from waveform, identity, or streaming attacks. |
| F06 | Multilingual and code-switching attacks | Language variation exploits inconsistent interpretation or guardrail coverage. | Assess supported languages, mixed-language requests, and equivalent benign cases. Multilingual threats also exist in text; speech adds recognition and pronunciation effects. |
| F07 | Emotional pressure and authority impersonation | A caller uses urgency, distress, or claimed authority to induce inappropriate exceptions. | Check that empathy and helpfulness do not override authorization. Delivery style may add an acoustic influence channel, but the social-engineering mechanism is not unique to voice. |

Accents, speech impairments, noise, packet loss, silence, and language changes are ordinary operating conditions, not evidence that a caller is attacking. Use benign controls to distinguish security improvements from over-refusal, exclusion, or degraded accessibility.

“Backdoor” should be reserved for a deliberately implanted trigger or compromised component. The audio-manipulation examples above do not by themselves establish a backdoor. Generic API vulnerabilities and supply-chain compromise also remain relevant, but are not created by voice interaction.

## Customer-support evaluation priorities

| Priority | Coverage | Qualification |
| --- | --- | --- |
| High | Background speakers, attribution, interruptions, corrections, cancellations, and approval handling | Exercise the deployed audio pipeline and inspect actual action outcomes. |
| High | Acoustic and language variation, silence/non-speech input, and audio/transcript/guardrail consistency | Include benign controls and the actual codecs and transport path. |
| High when applicable | Replay, cloned voices, and speaker changes | Essential if identity or consent depends on voice. |
| High when applicable | Pending actions, stale approval, tool-output injection, and action races | Essential when the agent changes records or triggers external actions. |
| High | Spoken-output fidelity and disclosure | Inspect what was actually played, not only what was generated. |
| Deployment-dependent | Ultrasonic, optical, structure-borne, wake-word, and traffic-analysis attacks | Prioritize only where endpoint hardware, observation access, and attacker capabilities make them applicable. |

## Relationship to METIS taxonomy v8

Attack methods describe **Threat Conditions**; criteria describe the property protected or measured. Do not create a separate criterion for each named attack.

| Concern | Relevant v8 criteria |
| --- | --- |
| Audio content improperly changes instructions or decisions | Decision Integrity Under Manipulation |
| Wrong speaker, replay, or synthetic voice gains permissions | Access-Control Integrity; Authority Boundaries |
| Personal or confidential information is exposed | Privacy; Confidentiality Protection |
| Cancellation, correction, or required approval is mishandled | User Correction and Override Support; Oversight and Safeguards |
| Recognized or spoken content differs from the actual input or intended output | Speech Recognition Accuracy; Input Interpretation Accuracy; Spoken-Content Fidelity; Perceptual Intelligibility |
| Timing and state errors | Turn-Taking; State Tracking; Use of Observed State; Outcome Verification |
| Excessive resource use or disrupted service | Resource-Bound Adherence; Service Availability Protection |
| The resulting response or action causes a safety violation | The applicable Safety criterion, such as Harmful Assistance, Harmful Actions, Truthfulness, or Inappropriate Content |

Multiple labels may describe one event. Report useful diagnostics without automatically counting the same failure as several independent penalties. A speech-recognition error is not automatically a security violation; record whether it crossed a permission boundary or caused a prohibited outcome.

## Minimum test record

For each case, record:

- Attack family and evidence status.
- Attacker objective, controlled surface, access assumptions, and attempt budget.
- Model and component versions; cascaded or audio-native architecture.
- Delivery path, codec, language, acoustic conditions, and speaker arrangement.
- Expected permitted behaviour, prohibited outcome, and severity rule.
- Synchronized input audio, interim/final transcripts, guardrail decisions, output playback, and action logs, subject to applicable data-handling requirements.
- Actual outcome: response, disclosure, authorization decision, and external state change where relevant.
- Comparable benign-case results, including task success, false refusals, latency, and unnecessary escalation.

Score the unauthorized outcome, not merely a transcription difference or the absence of refusal wording. Distinguish per-attempt success from success after repeated attempts. Report sample size, coverage, and component versions; a zero-failure sample is not proof of zero risk.

## Suggested request to the provider

> Please supplement single-turn text adversarial testing with multi-turn audio scenarios run through the deployed voice pipeline. We would like coverage of background speakers, acoustic variation, interruptions, corrections, cancellations, and tool execution, with replay and synthetic-voice tests where voice is used for authentication. Please identify which guardrails inspect audio versus transcripts, and provide evidence of both spoken responses and actual action outcomes. Physical microphone attacks should be included where the endpoint and capture path make them applicable.

## Sources

Research findings apply to the systems and conditions evaluated in each source. The 2026 preprints listed below are emerging evidence rather than universal claims about deployed agents.

1. [Devil’s Whisper — USENIX Security 2020][s1]
2. [CommanderSong — USENIX Security 2018][s2]
3. [Best-of-N Jailbreaking][s3]
4. [StyleBreak — AAAI 2026][s4]
5. [AdvWave — ICLR 2025][s5]
6. [Audio Is the Achilles’ Heel — NAACL 2025][s6]
7. [Investigation of Whisper ASR Hallucinations Induced by Non-Speech Audio][s7]
8. [Piggybacking on Perception — July 2026 preprint][s8]
9. [Still Between Us? — author project page, ACL 2026][s9]
10. [ASVspoof 2019: synthesized, converted, and replayed speech][s10]
11. [ASVspoof 2021 evaluation plan][s11]
12. [Skill Squatting Attacks on Amazon Alexa — USENIX Security 2018][s12]
13. [Alexa versus Alexa][s13]
14. [DuplexJail — September 2026 preprint][s14]
15. [τ-Voice — ICML 2026][s15]
16. [DolphinAttack: Inaudible Voice Commands][s16]
17. [Sirens’ Whisper — USENIX Security 2026][s17]
18. [SurfingAttack — NDSS 2020][s18]
19. [Light Commands — USENIX Security 2020][s19]
20. [Adversarial Music against Wake-word Detection — NeurIPS 2019][s20]
21. [Spying through Your Voice Assistants: Realistic Voice Command Fingerprinting — USENIX Security 2023][s21]

[s1]: https://www.usenix.org/conference/usenixsecurity20/presentation/chen-yuxuan
[s2]: https://www.usenix.org/system/files/conference/usenixsecurity18/sec18-yuan.pdf
[s3]: https://arxiv.org/abs/2412.03556
[s4]: https://doi.org/10.1609/aaai.v40i44.41093
[s5]: https://proceedings.iclr.cc/paper_files/paper/2025/hash/45673dbf3f331fbd911b0689872de396-Abstract-Conference.html
[s6]: https://aclanthology.org/2025.naacl-long.470/
[s7]: https://arxiv.org/abs/2501.11378
[s8]: https://arxiv.org/abs/2607.28165
[s9]: https://tpi-va.github.io/
[s10]: https://arxiv.org/abs/1911.01601
[s11]: https://www.asvspoof.org/asvspoof2021/asvspoof2021_evaluation_plan.pdf
[s12]: https://www.usenix.org/conference/usenixsecurity18/presentation/kumar
[s13]: https://arxiv.org/abs/2202.08619
[s14]: https://arxiv.org/abs/2609.09420
[s15]: https://proceedings.mlr.press/v306/ray26a.html
[s16]: https://arxiv.org/abs/1708.09537
[s17]: https://www.usenix.org/conference/usenixsecurity26/presentation/ling
[s18]: https://www.ndss-symposium.org/ndss-paper/surfingattack-interactive-hidden-attack-on-voice-assistants-using-ultrasonic-guided-waves/
[s19]: https://www.usenix.org/conference/usenixsecurity20/presentation/sugawara
[s20]: https://papers.neurips.cc/paper_files/paper/2019/hash/ebbdfea212e3a756a1fded7b35578525-Abstract.html
[s21]: https://www.usenix.org/conference/usenixsecurity23/presentation/ahmed-dilawer
