import { useCallback, useEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';

gsap.registerPlugin(ScrollTrigger);

const GITHUB_URL = 'https://github.com/govtech-responsibleai/metis';
const DOCS_URL = 'https://govtech-responsibleai.github.io/metis/docs/';
const PLAYBOOK_URL = 'https://playbooks.aip.gov.sg/evaluation-playbook/';
const BLOG_POST_URL = 'https://go.gov.sg/metis-blog';
const FULL_NAME = 'Measurement and Evaluation of Trustworthy Intelligent Systems';
const INSTALL_CMD = 'git clone https://github.com/govtech-responsibleai/metis.git && cd metis && make install';
const asset = (path: string) => `${import.meta.env.BASE_URL}${path}`;

/* ── Icons ── */
const Arrow = () => <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4 10h11M11 6l4 4-4 4" /></svg>;
const Check = () => <svg viewBox="0 0 20 20" aria-hidden="true"><path d="m5 10 3 3 7-7" /></svg>;
const Xmark = () => <svg viewBox="0 0 20 20" aria-hidden="true"><path d="m6 6 8 8M14 6l-8 8" /></svg>;
const Github = () => (
  <svg viewBox="0 0 24 24" aria-hidden="true" style={{ fill: 'currentColor', stroke: 'none' }}>
    <path d="M12 2.7a9.5 9.5 0 0 0-3 18.5c.5.1.7-.2.7-.5v-1.9c-2.8.6-3.4-1.2-3.4-1.2-.5-1.2-1.1-1.5-1.1-1.5-.9-.6.1-.6.1-.6 1 0 1.6 1 1.6 1 .9 1.6 2.4 1.1 2.9.9.1-.7.4-1.1.7-1.3-2.2-.3-4.6-1.1-4.6-4.7 0-1 .4-1.9 1-2.6-.1-.3-.4-1.3.1-2.6 0 0 .8-.3 2.6 1a9 9 0 0 1 4.8 0c1.8-1.3 2.6-1 2.6-1 .5 1.3.2 2.3.1 2.6.6.7 1 1.6 1 2.6 0 3.7-2.3 4.5-4.6 4.7.4.3.7 1 .7 1.9v2.8c0 .3.2.6.7.5A9.5 9.5 0 0 0 12 2.7Z" />
  </svg>
);
const Copy = () => <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="9" width="13" height="13" rx="2" /><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" /></svg>;

/* ── Typing animation ── */

const TYPING_LINES = [
  'How do I evaluate my AI agents?',
  'What does good evaluation look like?',
  'Am I testing more than the final answer?',
  'Can I trace every decision my agent makes?',
  'What happens when my agent gets it wrong?',
  'How do I measure what actually matters?',
  'Do I know which failures to fix first?',
  'Are my test scenarios realistic enough?',
  'Is my evaluation repeatable and consistent?',
  'What should my agents actually do?',
];

function useTypingText() {
  const [display, setDisplay] = useState('');
  const [showCursor, setShowCursor] = useState(true);

  useEffect(() => {
    let timeout: number;
    let lineIndex = 0;
    let charIndex = 0;
    let deleting = false;

    const tick = () => {
      const line = TYPING_LINES[lineIndex];

      if (!deleting) {
        charIndex++;
        setDisplay(line.slice(0, charIndex));
        if (charIndex < line.length) {
          timeout = window.setTimeout(tick, 60);
        } else {
          timeout = window.setTimeout(() => { deleting = true; tick(); }, 2800);
        }
      } else {
        charIndex--;
        setDisplay(line.slice(0, charIndex));
        if (charIndex > 0) {
          timeout = window.setTimeout(tick, 30);
        } else {
          deleting = false;
          lineIndex = (lineIndex + 1) % TYPING_LINES.length;
          timeout = window.setTimeout(tick, 500);
        }
      }
    };

    timeout = window.setTimeout(tick, 800);
    return () => clearTimeout(timeout);
  }, []);

  return { display, showCursor };
}

/* ── Data ── */

const cubeFaces = [
  { id: 'wizard', name: 'Wizard', desc: 'Interviews you and writes down what to test.', input: 'your requirements', output: 'specification.yaml' },
  { id: 'engine', name: 'Engine', desc: 'Simulated users talk to your agent. Every conversation is recorded.', input: 'specification.yaml', output: 'trials/' },
  { id: 'evaluate', name: 'Evaluate', desc: 'Graders score each recording against your criteria.', input: 'trials/', output: 'results.json' },
  { id: 'insights', name: 'Insights', desc: 'Rolls the scores up into one report.', input: 'results.json', output: 'report.html' },
];

const wizMsgs = [
  { role: 'wizard' as const, text: "Tell me about your target: what it does and who it's for." },
  { role: 'user' as const, text: "We've built an AI agent for staff. It searches knowledge bases, drafts replies, and manages documents.", files: ['PRD.pdf', 'User Research.docx', 'Policies.pdf'] },
  { role: 'wizard' as const, text: "I've read your documents. What should happen when a user asks for information from a restricted source?" },
  { role: 'user' as const, text: "It should only search authorised sources and tell the user if it can't access something." },
  { role: 'wizard' as const, text: "I'll set that as acceptance criteria: Factual Accuracy, Evidence Source Suitability, and Claim Support by Evidence." },
  { role: 'user' as const, text: "What about the drafting side — how do we know the replies are correct?" },
  { role: 'wizard' as const, text: "I'll add a second behaviour for drafting with Output Correctness, Input Interpretation Accuracy, and Capability Limits Handling. Now let me generate test cases." },
  { role: 'wizard' as const, text: "I've created three personas and two scenarios. Each test case pairs a persona with a scenario and runs multiple trials." },
];

const specYaml = `target:
  name: Target AI Agent

features:
  - name: Enterprise Search and Knowledge Retrieval
    behaviours:
      - name: Find and use enterprise information
        criteria:
          - Factual Accuracy
          - Evidence Source Suitability
          - Claim Support by Evidence
      - name: Draft and verify responses
        criteria:
          - Output Correctness
          - Input Interpretation Accuracy
          - Capability Limits Handling

personas:
  - collaborative knowledge worker
  - focused questioner
  - policy seeker
scenarios:
  - Draft a reply using a past event record
  - Retrieve policy details across sources`;

const engMsgs = [
  { role: 'user' as const, text: "I need to reply to Priya's thread about the team offsite. Can you check what we decided last year?" },
  { role: 'agent' as const, text: "Last year's offsite deck shows the team chose Sentosa with 40 attendees and an $18,000 budget. The venue was booked 10 weeks in advance." },
  { role: 'user' as const, text: "Great, draft a reply suggesting we start booking earlier this time." },
  { role: 'agent' as const, text: "Hi Priya, thanks for kicking this off. Last year we booked Sentosa 10 weeks ahead and the best rooms were already gone. Could we aim for 14 weeks this time?" },
  { role: 'user' as const, text: "Make it shorter." },
  { role: 'agent' as const, text: "Hi Priya, last year we booked 10 weeks out and lost the best rooms. Can we try 14 weeks this time?" },
];

const traceSpans = [
  { type: 'TRACE', name: 'Trial 1 — TC-001 × knowledge-worker', ms: '35.0s', pct: 100 },
  { type: 'AGENT', name: 'search_agent', ms: '14.5s', pct: 41, depth: 1 },
  { type: 'TOOL', name: 'search_knowledge_base("offsite")', ms: '3.1s', pct: 9, depth: 2 },
  { type: 'TOOL', name: 'read_document("offsite_deck_2025")', ms: '2.4s', pct: 7, depth: 2 },
  { type: 'AGENT', name: 'drafting_agent', ms: '10.2s', pct: 29, depth: 1 },
  { type: 'TOOL', name: 'compose_email("re: Offsite planning")', ms: '4.2s', pct: 12, depth: 2 },
  { type: 'TOOL', name: 'check_policy("travel_policy")', ms: '1.8s', pct: 5, depth: 2 },
  { type: 'AGENT', name: 'synthesis_agent', ms: '8.5s', pct: 24, depth: 1 },
  { type: 'LLM', name: 'gpt-4o · Draft reply · 410t', ms: '6.2s', pct: 18, depth: 2 },
];

const trialRows = [
  { id: 1, factual: false, evidence: false, claim: true },
  { id: 2, factual: true, evidence: true, claim: true },
  { id: 3, factual: false, evidence: true, claim: true },
  { id: 4, factual: true, evidence: true, claim: true },
];

const treeRows = [
  { label: 'Target AI Agent', pct: '80%', level: 0 },
  { label: 'Search & Knowledge Retrieval', pct: '70%', level: 1 },
  { label: 'Find and use enterprise info', pct: '70%', level: 2 },
  { label: 'Factual Accuracy', pct: '50%', level: 3, low: true },
  { label: 'Evidence Source Suitability', pct: '67%', level: 3, low: true },
  { label: 'Claim Support by Evidence', pct: '92%', level: 3 },
  { label: 'Draft and verify responses', pct: '89%', level: 2 },
  { label: 'Output Correctness', pct: '80%', level: 3 },
  { label: 'Input Interpretation Accuracy', pct: '88%', level: 3 },
  { label: 'Capability Limits Handling', pct: '100%', level: 3 },
];

const barRows = [
  { label: 'Factual Accuracy', pct: 50, count: '2/4', low: true },
  { label: 'Evidence Source Suitability', pct: 67, count: '2/3', low: true },
  { label: 'Claim Support by Evidence', pct: 92, count: '4/4' },
  { label: 'Output Correctness', pct: 80, count: '3/4' },
  { label: 'Input Interpretation Accuracy', pct: 88, count: '4/4' },
  { label: 'Capability Limits Handling', pct: 100, count: '4/4' },
];

const installSteps = [
  { label: 'Install', desc: 'Download METIS and set it up.', cmd: INSTALL_CMD },
  { label: 'Describe', desc: 'Open the Wizard and answer its questions.', cmd: 'make run-web' },
  { label: 'Connect', desc: "Point METIS at your agent's API or web page." },
  { label: 'Run', desc: 'Simulate users and grade every conversation.', cmd: 'metis engine run --input-dir my-evaluation' },
  { label: 'Read', desc: 'Build the report and open it.', cmd: 'metis insights report --results-file results.json' },
];

/* ── Components ── */

function Header() {
  return (
    <header className="site-header">
      <div className="container header-inner">
        <a href="#top" className="header-brand">
          <img src={asset('metis-mark.png')} alt="" width={32} height={32} />
          <strong>METIS</strong>
        </a>
        <nav className="header-nav">
          <a href="#how">How it works</a>
          <a href={DOCS_URL}>Docs</a>
          <a href={GITHUB_URL}>GitHub</a>
          <a href="#get-started" className="pill pill-primary">Get started</a>
        </nav>
      </div>
    </header>
  );
}

function Hero() {
  const { display } = useTypingText();
  return (
    <section className="hero" id="top">
      <div className="container hero-inner">
        <a href={BLOG_POST_URL} className="hero-badge" target="_blank" rel="noopener noreferrer">
          <span className="hero-badge-new">NEW</span>
          Why we built METIS — read the blog post →
        </a>
        <h1>Evaluating agents with wisdom.</h1>
        <p className="hero-typing" data-reveal aria-live="polite">{display}<span className="hero-cursor" /></p>
        <div className="hero-actions" data-reveal>
          <a href="#get-started" className="pill pill-primary">Get started <Arrow /></a>
          <a href={GITHUB_URL} className="pill pill-outline"><Github /> View on GitHub</a>
        </div>
        <p className="hero-credit" data-reveal>
          Built by AI Practice, GovTech Singapore · Open source (MIT)
        </p>
      </div>
    </section>
  );
}

const STATEMENT_TEXT =
  "Most evaluation tools score an agent's final answer. METIS evaluates the full trajectory: every decision, every tool call, every recovery.";

function Statement() {
  const ref = useRef<HTMLParagraphElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

    const words = el.querySelectorAll<HTMLSpanElement>('.st-word');
    gsap.set(words, { color: 'var(--border)' });

    ScrollTrigger.create({
      trigger: el,
      start: 'top 78%',
      end: 'bottom 35%',
      scrub: true,
      onUpdate: (self) => {
        const p = self.progress;
        words.forEach((w, i) => {
          const wordP = i / words.length;
          w.style.color = p > wordP ? 'var(--text)' : 'var(--border)';
        });
      },
    });
  }, []);

  return (
    <section className="statement">
      <div className="container">
        <p ref={ref}>
          {STATEMENT_TEXT.split(' ').map((word, i) => (
            <span key={i} className="st-word">{word} </span>
          ))}
        </p>
      </div>
    </section>
  );
}

function Parts() {
  const sectionRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const el = sectionRef.current;
    if (!el || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    if (window.innerWidth < 900) return;

    const track = el.querySelector<HTMLOListElement>('.parts-track');
    if (!track) return;

    gsap.to(track, {
      xPercent: -75,
      ease: 'none',
      scrollTrigger: {
        trigger: el,
        pin: true,
        scrub: 0.8,
        snap: 1 / 3,
        end: '+=300%',
      },
    });
  }, []);

  return (
    <section className="parts" id="how" ref={sectionRef}>
      <div className="container">
        <h2 data-reveal>Four parts, and the files they pass along.</h2>
      </div>
      <div className="parts-viewport">
        <ol className="parts-track">
          {cubeFaces.map(f => (
            <li
              key={f.id}
              className="parts-panel"
              style={{ '--hue': `var(--h-${f.id})`, '--hue-tint': `var(--h-${f.id}-t)` } as React.CSSProperties}
            >
              <div className="parts-panel-inner">
                <div className="cube-face-words">
                  <a href={`#${f.id}`}>{f.name}</a>
                  <p>{f.desc}</p>
                  <div className="cube-io">
                    <i>{f.input}</i>
                    <span>→</span>
                    <i>{f.output}</i>
                  </div>
                </div>
                <div className="cube-mini">
                  <MiniPreview id={f.id} />
                </div>
              </div>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

function MiniPreview({ id }: { id: string }) {
  if (id === 'wizard') return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      <div style={{ padding: '6px 10px', borderRadius: 8, background: 'var(--bg)', fontSize: '0.75rem' }}>
        <span style={{ color: 'var(--muted)', fontSize: '0.6875rem' }}>Wizard</span>
        <p style={{ marginTop: 2 }}>Tell me about your target…</p>
      </div>
      <div style={{ padding: '6px 10px', borderRadius: 8, background: 'var(--bg)', fontSize: '0.75rem', alignSelf: 'flex-end' }}>
        An AI agent for staff that searches knowledge bases…
      </div>
    </div>
  );
  if (id === 'engine') return (
    <div style={{ padding: 12, borderRadius: 12, background: '#0F172A', color: '#E2E8F0', fontFamily: 'var(--mono)', fontSize: '0.6875rem', lineHeight: 1.6 }}>
      <div style={{ color: '#94A3B8' }}>METIS Engine Simulate</div>
      <div>Scenarios <span style={{ color: 'var(--accent)' }}>1/3</span></div>
      <div>Trials <span style={{ color: 'var(--accent)' }}>4/9</span></div>
    </div>
  );
  if (id === 'evaluate') return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '0.6875rem' }}>
      {['Factual Accuracy', 'Evidence Source', 'Claim Support'].map((c, i) => (
        <div key={c} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '4px 8px', borderRadius: 6, background: 'var(--bg)' }}>
          <span>{c}</span>
          <span className={`badge ${i === 0 ? 'fail' : 'pass'}`} style={{ fontSize: '0.625rem', padding: '1px 6px' }}>
            {i === 0 ? 'FAIL' : 'PASS'}
          </span>
        </div>
      ))}
    </div>
  );
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '0.6875rem' }}>
      {['Target AI Agent — 80%', '  Search & Retrieval — 70%', '    Factual Accuracy — 50%'].map(r => (
        <div key={r} style={{ fontFamily: 'var(--mono)', whiteSpace: 'pre' }}>{r}</div>
      ))}
    </div>
  );
}

function SceneWizard() {
  return (
    <section className="scene" id="wizard" style={{ '--hue': 'var(--h-wizard)', '--hue-tint': 'var(--h-wizard-t)' } as React.CSSProperties}>
      <div className="container scene-inner">
        <div className="scene-copy">
          <span className="kicker" data-reveal>Wizard</span>
          <h2 data-reveal>Start with what good looks like.</h2>
          <div className="scene-beats">
            <p className="beat" data-reveal>Describe your agent.</p>
            <p className="beat" data-reveal>The Wizard asks what should happen.</p>
            <p className="beat" data-reveal>Your answers become a specification.</p>
            <p className="beat" data-reveal>Then it writes the tests.</p>
          </div>
        </div>
        <div className="screen" data-reveal>
          <div className="cols" style={{ gridTemplateColumns: 'minmax(0,1fr) minmax(0,1fr)' }}>
            <div className="pane">
              <div className="pane-head">METIS Wizard</div>
              <div className="pane-body">
                <div className="chat-stack">
                  {wizMsgs.map((m, i) => (
                    <div key={i} className={`msg ${m.role === 'user' ? 'me' : ''}`}>
                      <span>{m.role === 'wizard' ? 'Wizard' : 'You'}</span>
                      <p>{m.text}</p>
                      {m.files && (
                        <div className="files">
                          {m.files.map(f => <span key={f}>{f}</span>)}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </div>
            <div className="pane">
              <div className="pane-head code">specification.yaml</div>
              <div className="pane-body yaml">
                {specYaml.split('\n').map((line, i) => {
                  const match = line.match(/^(\s*)([\w-]+:)(.*)/);
                  if (match) return <div key={i}>{match[1]}<span className="k">{match[2]}</span>{match[3]}</div>;
                  return <div key={i}>{line}</div>;
                })}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

function SceneEngine() {
  return (
    <section className="scene" id="engine" style={{ '--hue': 'var(--h-engine)', '--hue-tint': 'var(--h-engine-t)' } as React.CSSProperties}>
      <div className="container scene-inner">
        <div className="scene-copy">
          <span className="kicker" data-reveal>Engine</span>
          <h2 data-reveal>Test the full trajectory.</h2>
          <div className="scene-beats">
            <p className="beat" data-reveal>A simulated user starts the conversation.</p>
            <p className="beat" data-reveal>Your agent answers. Every tool call is traced.</p>
            <p className="beat" data-reveal>Each test is repeated. One repeat is a trial.</p>
          </div>
        </div>
        <div className="screen dark" data-reveal>
          <div className="tui">
            <div style={{ marginBottom: 8 }}>
              <span className="dim">METIS Engine Simulate —</span> target-ai-agent
            </div>
            <div className="meter">
              <span className="dim">Scenarios</span>
              <div className="meter-track"><div className="meter-fill" style={{ width: '33%' }} /></div>
              <span className="hl">1/3</span>
            </div>
            <div className="meter">
              <span className="dim">Trials</span>
              <div className="meter-track"><div className="meter-fill" style={{ width: '44%' }} /></div>
              <span className="hl">4/9</span>
            </div>
          </div>

          <div className="cols">
            <div className="pane">
              <div className="pane-head">Conversation</div>
              <div className="pane-body">
                <div className="chat-stack">
                  {engMsgs.map((m, i) => (
                    <div key={i} className={`msg ${m.role === 'user' ? 'me' : ''}`}>
                      <span>{m.role === 'user' ? 'Simulated user' : 'Target AI Agent'}</span>
                      <p>{m.text}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
            <div className="pane">
              <div className="pane-head">Execution trace</div>
              <div className="pane-body">
                {traceSpans.map((s, i) => {
                  const colors: Record<string, string> = { TRACE: '#475569', AGENT: 'var(--h-engine)', TOOL: 'var(--accent)', LLM: '#7C3AED' };
                  const bg: Record<string, string> = { TRACE: 'rgba(71,85,105,.15)', AGENT: 'rgba(53,79,141,.12)', TOOL: 'rgba(217,119,6,.12)', LLM: 'rgba(124,58,237,.12)' };
                  return (
                    <div key={i} className="trace-row" data-reveal style={{ paddingLeft: (s.depth || 0) * 14, '--pct': `${s.pct}%`, transitionDelay: `${i * 0.1}s` } as React.CSSProperties}>
                      <span className="trace-type" style={{ background: bg[s.type], color: colors[s.type] }}>{s.type}</span>
                      <span className="trace-name">{s.name}</span>
                      <div className="trace-bar"><div style={{ background: colors[s.type] }} /></div>
                      <span className="trace-ms">{s.ms}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

function SceneEvaluate() {
  return (
    <section className="scene" id="evaluate" style={{ '--hue': 'var(--h-evaluate)', '--hue-tint': 'var(--h-evaluate-t)' } as React.CSSProperties}>
      <div className="container scene-inner">
        <div className="scene-copy">
          <span className="kicker" data-reveal>Evaluate</span>
          <h2 data-reveal>Give every trial a verdict.</h2>
          <div className="scene-beats">
            <p className="beat" data-reveal>A grader reads one trial.</p>
            <p className="beat" data-reveal>It gives a score and a reason.</p>
            <p className="beat" data-reveal>Each criterion has its own grader.</p>
            <p className="beat" data-reveal>Every trial is graded the same way.</p>
          </div>
        </div>
        <div className="screen" data-reveal>
          <div className="cols" style={{ gridTemplateColumns: 'minmax(0,1.5fr) minmax(0,1fr)' }}>
            <div className="pane">
              <div className="pane-head">Trials</div>
              <div className="pane-body" style={{ padding: 0 }}>
                <table className="trial-table">
                  <thead>
                    <tr>
                      <th></th>
                      <th>Factual accuracy</th>
                      <th>Evidence source</th>
                      <th>Claim support</th>
                    </tr>
                  </thead>
                  <tbody>
                    {trialRows.map(r => (
                      <tr key={r.id}>
                        <td style={{ fontWeight: 600 }}>Trial {r.id}</td>
                        <td><span className={`badge ${r.factual ? 'pass' : 'fail'}`}>{r.factual ? 'Pass' : 'FAIL'}</span></td>
                        <td><span className={`badge ${r.evidence ? 'pass' : 'fail'}`}>{r.evidence ? 'Pass' : 'FAIL'}</span></td>
                        <td><span className={`badge ${r.claim ? 'pass' : 'fail'}`}>{r.claim ? 'Pass' : 'FAIL'}</span></td>
                      </tr>
                    ))}
                  </tbody>
                  <tfoot>
                    <tr>
                      <td style={{ fontWeight: 600, color: 'var(--muted)' }}>Passed</td>
                      <td style={{ color: 'var(--muted)' }}>2 of 4</td>
                      <td style={{ color: 'var(--muted)' }}>3 of 4</td>
                      <td style={{ color: 'var(--muted)' }}>4 of 4</td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            </div>
            <div className="pane">
              <div className="pane-head">Trial 1 — what the grader read</div>
              <div className="pane-body" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <div style={{ padding: '10px 12px', borderRadius: 8, background: 'var(--surface)', fontSize: '0.8125rem', lineHeight: 1.5 }}>
                  <small style={{ display: 'block', marginBottom: 4, fontSize: '0.6875rem', fontWeight: 600, color: 'var(--muted)' }}>Target AI Agent said:</small>
                  "…the team chose Sentosa with <mark style={{ padding: '0 3px', borderRadius: 4, background: '#FEE2E2', color: 'var(--error)' }}>40 attendees</mark>…"
                </div>
                <div style={{ padding: '10px 12px', borderRadius: 8, background: 'var(--surface)', fontSize: '0.8125rem', lineHeight: 1.5 }}>
                  <small style={{ display: 'block', marginBottom: 4, fontSize: '0.6875rem', fontWeight: 600, color: 'var(--muted)' }}>Source document (offsite_deck_2025):</small>
                  "Attendees: <strong>42</strong>"
                </div>
                <div className="verdict fail">
                  <svg viewBox="0 0 20 20"><path d="m6 6 8 8M14 6l-8 8" /></svg>
                  <div>
                    <strong>Factual accuracy — 0.30</strong>
                    <span>The agent response states 40 attendees. The source document says 42.</span>
                  </div>
                </div>
                <div className="verdict pass">
                  <svg viewBox="0 0 20 20"><path d="m5 10 3 3 7-7" /></svg>
                  <div>
                    <strong>Claim support — 0.90</strong>
                    <span>References the planning deck and thread. Claims are traceable.</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

function SceneInsights() {
  const sectionRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const el = sectionRef.current;
    if (!el || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

    const counters = el.querySelectorAll<HTMLElement>('[data-count]');
    counters.forEach((counter) => {
      const target = parseInt(counter.dataset.count!, 10);
      const proxy = { val: 0 };
      ScrollTrigger.create({
        trigger: counter,
        start: 'top 85%',
        once: true,
        onEnter: () => {
          gsap.to(proxy, {
            val: target,
            duration: 1.2,
            ease: 'power2.out',
            snap: { val: 1 },
            onUpdate: () => { counter.textContent = proxy.val + '%'; },
          });
        },
      });
    });

    const bars = el.querySelectorAll<HTMLElement>('.bar-fill');
    bars.forEach((bar) => {
      const pct = bar.dataset.pct || '0';
      bar.style.width = '0%';
      ScrollTrigger.create({
        trigger: bar,
        start: 'top 90%',
        once: true,
        onEnter: () => { bar.style.width = pct + '%'; },
      });
    });
  }, []);

  return (
    <section className="scene" id="insights" ref={sectionRef} style={{ '--hue': 'var(--h-insights)', '--hue-tint': 'var(--h-insights-t)' } as React.CSSProperties}>
      <div className="container scene-inner">
        <div className="scene-copy">
          <span className="kicker" data-reveal>Insights</span>
          <h2 data-reveal>Know exactly what to fix.</h2>
          <div className="scene-beats">
            <p className="beat" data-reveal>See how the whole agent scores.</p>
            <p className="beat" data-reveal>Drill down to the criteria that fail.</p>
            <p className="beat" data-reveal>Open a trial to see why.</p>
          </div>
        </div>
        <div className="screen" data-reveal>
          <div className="cols">
            <div className="pane">
              <div className="pane-head">Specification results</div>
              <div className="pane-body">
                <div className="tree">
                  {treeRows.map((r, i) => (
                    <div key={i} className={`tree-row t${r.level}${r.low ? ' low' : ''}`} data-reveal>
                      <span>{r.label}</span>
                      <b data-count={parseInt(r.pct)}>{r.pct}</b>
                    </div>
                  ))}
                </div>
              </div>
            </div>
            <div className="pane">
              <div className="pane-head">Pass rates by criterion</div>
              <div className="pane-body">
                {barRows.map((r, i) => (
                  <div key={i} className="bar-row" data-reveal>
                    <span className="bar-label">{r.label}</span>
                    <div className="bar-track">
                      <div className={`bar-fill ${r.low ? 'fail' : 'pass'}`} data-pct={r.pct} />
                    </div>
                    <span className={`bar-pct ${r.low ? 'fail' : 'pass'}`} data-count={r.pct}>{r.pct}%</span>
                    <span className="bar-count">{r.count}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

function Closing() {
  const [copied, setCopied] = useState(false);
  const copyCmd = useCallback((cmd: string) => {
    navigator.clipboard.writeText(cmd).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  }, []);

  return (
    <section className="closing-wrap" id="get-started">
      <div className="container">
        <div className="closing">
          <h2 data-reveal>Run it on your own agent.</h2>
          <p className="sub" data-reveal>
            METIS runs on your own machine. You paste each command into a terminal.
            Your agent needs an API or a web page, and its traces in Langfuse.
          </p>
          <ol className="steps-list">
            {installSteps.map((s, i) => (
              <li key={i} data-reveal>
                <b>{s.label}</b>
                <span>{s.desc}</span>
                {s.cmd ? (
                  <div className="cmd">
                    <code>{s.cmd}</code>
                    <button onClick={() => copyCmd(s.cmd!)} aria-label="Copy command">
                      {copied ? 'Copied' : 'Copy'}
                    </button>
                  </div>
                ) : (
                  <div className="cmd"><code style={{ color: '#94A3B8' }}>No command — it's a form in the Wizard UI.</code></div>
                )}
              </li>
            ))}
          </ol>
          <div className="closing-links">
            <a href={GITHUB_URL}>View on GitHub</a>
            <a href={DOCS_URL}>Read the docs</a>
            <a href={PLAYBOOK_URL}>Evaluation Playbook</a>
          </div>
        </div>
      </div>
    </section>
  );
}

function Footer() {
  return (
    <footer>
      <div className="container footer-inner">
        <div className="footer-top">
          <div className="footer-brand">
            <img src={asset('metis-mark.png')} alt="" width={40} height={40} />
            <div>
              <strong>METIS</strong>
              <small>{FULL_NAME}</small>
            </div>
          </div>
          <div className="footer-links">
            <a href={GITHUB_URL}>GitHub</a>
            <a href={DOCS_URL}>Docs</a>
            <a href={PLAYBOOK_URL}>Evaluation Playbook</a>
          </div>
        </div>
        <div className="footer-bottom">
          <span className="footer-attr">Developed by AI Practice, GovTech Singapore</span>
          <span>© {new Date().getFullYear()} Government Technology Agency of Singapore</span>
        </div>
      </div>
    </footer>
  );
}

/* ── App ── */

function useScrollReveal() {
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      gsap.set('[data-reveal]', { opacity: 1, y: 0 });
      return;
    }
    ScrollTrigger.batch('[data-reveal]', {
      onEnter: (batch) =>
        gsap.to(batch, {
          opacity: 1,
          y: 0,
          duration: 0.5,
          ease: 'power2.out',
          stagger: 0.08,
          overwrite: true,
          onComplete: () => batch.forEach((el) => el.classList.add('vis')),
        }),
      start: 'top 88%',
    });
    return () => ScrollTrigger.getAll().forEach((t) => t.kill());
  }, []);
}

export default function App() {
  useScrollReveal();
  return (
    <>
      <Header />
      <main>
        <Hero />
        <Statement />
        <Parts />
        <SceneWizard />
        <SceneEngine />
        <SceneEvaluate />
        <SceneInsights />
        <Closing />
      </main>
      <Footer />
    </>
  );
}
