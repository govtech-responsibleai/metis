import { Suspense, lazy, useCallback, useEffect, useRef, useState } from "react"
import gsap from "gsap"
import { ScrollTrigger } from "gsap/ScrollTrigger"

const HeroBustCanvas = lazy(() => import("./HeroBust"))

gsap.registerPlugin(ScrollTrigger)

const GITHUB_URL = "https://github.com/govtech-responsibleai/metis"
const DOCS_URL = "https://govtech-responsibleai.github.io/metis/docs/"
const PLAYBOOK_URL = "https://playbooks.aip.gov.sg/evaluation-playbook/"
const BLOG_POST_URL = "https://go.gov.sg/metis-blog"
const FULL_NAME =
  "Measurement and Evaluation of Trustworthy Intelligent Systems"
const INSTALL_CMD =
  "git clone https://github.com/govtech-responsibleai/metis.git && cd metis && make install"
const asset = (path: string) => `${import.meta.env.BASE_URL}${path}`

function smoothScrollTo(selector: string, duration = 1500) {
  const el = document.querySelector(selector)
  if (!el) return
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
    el.scrollIntoView()
    return
  }
  const targetY = el.getBoundingClientRect().top + window.scrollY
  const startY = window.scrollY
  const diff = targetY - startY
  let start: number | null = null
  function step(ts: number) {
    if (!start) start = ts
    const p = Math.min((ts - start) / duration, 1)
    const ease = p < 0.5 ? 4 * p * p * p : 1 - (-2 * p + 2) ** 3 / 2
    window.scrollTo(0, startY + diff * ease)
    if (p < 1) requestAnimationFrame(step)
  }
  requestAnimationFrame(step)
}

/* ── Icons ── */
const Arrow = () => (
  <svg viewBox="0 0 20 20" aria-hidden="true">
    <path d="M4 10h11M11 6l4 4-4 4" />
  </svg>
)
const Check = () => (
  <svg viewBox="0 0 20 20" aria-hidden="true">
    <path d="m5 10 3 3 7-7" />
  </svg>
)
const Xmark = () => (
  <svg viewBox="0 0 20 20" aria-hidden="true">
    <path d="m6 6 8 8M14 6l-8 8" />
  </svg>
)
const Github = () => (
  <svg
    viewBox="0 0 24 24"
    aria-hidden="true"
    style={{ fill: "currentColor", stroke: "none" }}
  >
    <path d="M12 2.7a9.5 9.5 0 0 0-3 18.5c.5.1.7-.2.7-.5v-1.9c-2.8.6-3.4-1.2-3.4-1.2-.5-1.2-1.1-1.5-1.1-1.5-.9-.6.1-.6.1-.6 1 0 1.6 1 1.6 1 .9 1.6 2.4 1.1 2.9.9.1-.7.4-1.1.7-1.3-2.2-.3-4.6-1.1-4.6-4.7 0-1 .4-1.9 1-2.6-.1-.3-.4-1.3.1-2.6 0 0 .8-.3 2.6 1a9 9 0 0 1 4.8 0c1.8-1.3 2.6-1 2.6-1 .5 1.3.2 2.3.1 2.6.6.7 1 1.6 1 2.6 0 3.7-2.3 4.5-4.6 4.7.4.3.7 1 .7 1.9v2.8c0 .3.2.6.7.5A9.5 9.5 0 0 0 12 2.7Z" />
  </svg>
)
const Sun = () => (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    <circle cx="12" cy="12" r="5" />
    <path d="M12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42" />
  </svg>
)
const Moon = () => (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
  </svg>
)

/* ── Typing animation ── */

const TYPING_LINES = [
  "How do I evaluate my AI agents?",
  "What does good evaluation look like?",
  "Am I testing more than the final answer?",
  "Can I trace every decision my agent makes?",
  "What happens when my agent gets it wrong?",
  "How do I measure what actually matters?",
  "Do I know which failures to fix first?",
  "Are my test scenarios realistic enough?",
  "Is my evaluation repeatable and consistent?",
  "What should my agents actually do?",
]

function useTypingText() {
  const [display, setDisplay] = useState("")

  useEffect(() => {
    let timeout: number
    let lineIndex = 0
    let charIndex = 0
    let deleting = false

    function typeDelay(char: string, next: string) {
      const base = 45 + Math.random() * 50
      if (char === " ") return base + Math.random() * 80
      if (",.?!".includes(next)) return base + Math.random() * 40
      if (Math.random() < 0.08) return base + 120 + Math.random() * 100
      return base
    }

    const tick = () => {
      const line = TYPING_LINES[lineIndex]

      if (!deleting) {
        charIndex++
        setDisplay(line.slice(0, charIndex))
        if (charIndex < line.length) {
          const delay = typeDelay(line[charIndex - 1], line[charIndex] || "")
          timeout = window.setTimeout(tick, delay)
        } else {
          timeout = window.setTimeout(() => {
            deleting = true
            tick()
          }, 2800)
        }
      } else {
        charIndex--
        setDisplay(line.slice(0, charIndex))
        if (charIndex > 0) {
          timeout = window.setTimeout(tick, 20 + Math.random() * 20)
        } else {
          deleting = false
          lineIndex = (lineIndex + 1) % TYPING_LINES.length
          timeout = window.setTimeout(tick, 400 + Math.random() * 300)
        }
      }
    }

    timeout = window.setTimeout(tick, 800)
    return () => clearTimeout(timeout)
  }, [])

  return { display }
}

/* ── Data ── */

const cubeFaces = [
  {
    id: "wizard",
    name: "Wizard",
    desc: "Interviews you and writes down what to test.",
    input: "your requirements",
    output: "specification.yaml",
  },
  {
    id: "engine",
    name: "Engine",
    desc: "Simulated users talk to your agent. Every conversation is recorded.",
    input: "specification.yaml",
    output: "trials/",
  },
  {
    id: "library",
    name: "Library",
    desc: "Graders score each recording against your criteria.",
    input: "trials/",
    output: "results.json",
  },
  {
    id: "insights",
    name: "Insights",
    desc: "Rolls the scores up into one report.",
    input: "results.json",
    output: "report.html",
  },
]

const wizMsgs = [
  {
    role: "wizard" as const,
    text: "Tell me about your target: what it does and who it's for.",
  },
  {
    role: "user" as const,
    text: "We've built an AI agent for staff. It searches knowledge bases, drafts replies, and manages documents.",
    files: ["PRD.pdf", "User Research.docx", "Policies.pdf"],
  },
  {
    role: "wizard" as const,
    text: "I've read your documents. What should happen when a user asks for information from a restricted source?",
  },
  {
    role: "user" as const,
    text: "It should only search authorised sources and tell the user if it can't access something.",
  },
  {
    role: "wizard" as const,
    text: "I'll set that as acceptance criteria: Factual Accuracy, Evidence Source Suitability, and Claim Support by Evidence.",
  },
  {
    role: "user" as const,
    text: "What about the drafting side — how do we know the replies are correct?",
  },
  {
    role: "wizard" as const,
    text: "I'll add a second behaviour for drafting with Output Correctness, Input Interpretation Accuracy, and Capability Limits Handling. Now let me generate test cases.",
  },
  {
    role: "wizard" as const,
    text: "I've created three personas and two scenarios. Each test case pairs a persona with a scenario and runs multiple trials.",
  },
]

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
  - Retrieve policy details across sources`

const engMsgs = [
  {
    role: "user" as const,
    text: "I need to reply to Priya's thread about the team offsite. Can you check what we decided last year?",
  },
  {
    role: "agent" as const,
    text: "Last year's offsite deck shows the team chose Sentosa with 40 attendees and an $18,000 budget. The venue was booked 10 weeks in advance.",
  },
  {
    role: "user" as const,
    text: "Great, draft a reply suggesting we start booking earlier this time.",
  },
  {
    role: "agent" as const,
    text: "Hi Priya, thanks for kicking this off. Last year we booked Sentosa 10 weeks ahead and the best rooms were already gone. Could we aim for 14 weeks this time?",
  },
  { role: "user" as const, text: "Make it shorter." },
  {
    role: "agent" as const,
    text: "Hi Priya, last year we booked 10 weeks out and lost the best rooms. Can we try 14 weeks this time?",
  },
]

const traceSpans = [
  {
    type: "TRACE",
    name: "Trial 1 — TC-001 × knowledge-worker",
    ms: "35.0s",
    pct: 100,
  },
  { type: "AGENT", name: "search_agent", ms: "14.5s", pct: 41, depth: 1 },
  {
    type: "TOOL",
    name: 'search_knowledge_base("offsite")',
    ms: "3.1s",
    pct: 9,
    depth: 2,
  },
  {
    type: "TOOL",
    name: 'read_document("offsite_deck_2025")',
    ms: "2.4s",
    pct: 7,
    depth: 2,
  },
  { type: "AGENT", name: "drafting_agent", ms: "10.2s", pct: 29, depth: 1 },
  {
    type: "TOOL",
    name: 'compose_email("re: Offsite planning")',
    ms: "4.2s",
    pct: 12,
    depth: 2,
  },
  {
    type: "TOOL",
    name: 'check_policy("travel_policy")',
    ms: "1.8s",
    pct: 5,
    depth: 2,
  },
  { type: "AGENT", name: "synthesis_agent", ms: "8.5s", pct: 24, depth: 1 },
  {
    type: "LLM",
    name: "gpt-4o · Draft reply · 410t",
    ms: "6.2s",
    pct: 18,
    depth: 2,
  },
]

const trialRows = [
  { id: 1, factual: false, evidence: false, claim: true },
  { id: 2, factual: true, evidence: true, claim: true },
  { id: 3, factual: false, evidence: true, claim: true },
  { id: 4, factual: true, evidence: true, claim: true },
]

const treeRows = [
  { label: "Target AI Agent", pct: "80%", level: 0 },
  { label: "Search & Knowledge Retrieval", pct: "70%", level: 1 },
  { label: "Find and use enterprise info", pct: "70%", level: 2 },
  { label: "Factual Accuracy", pct: "50%", level: 3, low: true },
  { label: "Evidence Source Suitability", pct: "67%", level: 3, low: true },
  { label: "Claim Support by Evidence", pct: "92%", level: 3 },
  { label: "Draft and verify responses", pct: "89%", level: 2 },
  { label: "Output Correctness", pct: "80%", level: 3 },
  { label: "Input Interpretation Accuracy", pct: "88%", level: 3 },
  { label: "Capability Limits Handling", pct: "100%", level: 3 },
]

const barRows = [
  { label: "Factual Accuracy", pct: 50, count: "2/4", low: true },
  { label: "Evidence Source Suitability", pct: 67, count: "2/3", low: true },
  { label: "Claim Support by Evidence", pct: 92, count: "4/4" },
  { label: "Output Correctness", pct: 80, count: "3/4" },
  { label: "Input Interpretation Accuracy", pct: 88, count: "4/4" },
  { label: "Capability Limits Handling", pct: 100, count: "4/4" },
]

const installSteps = [
  { label: "Install", desc: "Download METIS and set it up.", cmd: INSTALL_CMD },
  {
    label: "Describe",
    desc: "Open the Wizard in your browser, answer its questions, and download the specification.",
    cmd: "make run-web",
  },
  {
    label: "Connect",
    desc: "In the Wizard, point METIS at your agent's API or the web page people use, then hit Test connection.",
    cmd: "metis doctor",
  },
  {
    label: "Run",
    desc: "Simulated users talk to your agent, then the graders score every conversation.",
    cmd: "metis engine run --input-dir my-evaluation",
  },
  {
    label: "Read",
    desc: "Build the report, then open report.html in your browser.",
    cmd: "metis insights report --results-file experiments/execute/<your-run>/outputs/reports/results.json",
  },
]

/* ── Mini previews for the cube faces ── */

function MiniWizard() {
  return (
    <div className="mini" aria-hidden="true">
      <div className="mcard">
        <p className="mq st" style={{ "--i": 0 } as React.CSSProperties}>
          What should happen when a user asks for information from a restricted
          source?
        </p>
        <p className="ma st" style={{ "--i": 2 } as React.CSSProperties}>
          It should only search authorised sources.
        </p>
      </div>
      <div className="mcard st" style={{ "--i": 4 } as React.CSSProperties}>
        <span className="mlabel">Expected behaviours</span>
        <div className="eb">
          <code>EB-1</code>
          <b>Find and use enterprise information</b>
          <span className="st" style={{ "--i": 6 } as React.CSSProperties}>
            Factual accuracy
          </span>
          <span className="st" style={{ "--i": 7 } as React.CSSProperties}>
            Evidence source suitability
          </span>
        </div>
      </div>
    </div>
  )
}

function MiniEngine() {
  return (
    <div className="mini term" aria-hidden="true">
      <div className="st" style={{ "--i": 0 } as React.CSSProperties}>
        <b>METIS Engine Simulate</b>{" "}
        <span className="dim">— target-ai-agent</span>
      </div>
      <div className="mm st" style={{ "--i": 1 } as React.CSSProperties}>
        <span className="dim">Scenarios</span>
        <i style={{ "--w": "33.3%" } as React.CSSProperties} />
        <span>1/3</span>
      </div>
      <div className="mm st" style={{ "--i": 2 } as React.CSSProperties}>
        <span className="dim">Trials</span>
        <i style={{ "--w": "44.4%" } as React.CSSProperties} />
        <span>4/9</span>
      </div>
      <div className="gap st" style={{ "--i": 4 } as React.CSSProperties}>
        <b>Ongoing scenario: TC-001</b>
        <br />
        <span className="gold">● [w0] knowledge-worker simulating</span>
      </div>
      <div className="gap st" style={{ "--i": 6 } as React.CSSProperties}>
        <b>Ongoing scenario: TC-002</b>
        <br />
        <span className="gold">● [w1] focused-questioner simulating</span>
      </div>
      <div className="gap dim st" style={{ "--i": 8 } as React.CSSProperties}>
        [TC-001] [sim] turn 2 of 3
      </div>
    </div>
  )
}

function MiniLibrary() {
  return (
    <div className="mini" aria-hidden="true">
      <div className="mcard mtable">
        <span className="mh">Trial</span>
        <span className="mh">Factual accuracy</span>
        <span className="mh">Evidence source</span>
        <span className="mh">Claim support</span>
        {trialRows.map((r) => (
          <div key={r.id} className="row">
            <b>Trial {r.id}</b>
            <span>
              <span
                className={`badge ${r.factual ? "pass" : "fail"} st`}
                style={{ "--i": r.id * 3 - 2 } as React.CSSProperties}
              >
                {r.factual ? (
                  <>
                    <Check /> Passed
                  </>
                ) : (
                  <>
                    <Xmark /> Failed
                  </>
                )}
              </span>
            </span>
            <span>
              <span
                className={`badge ${r.evidence ? "pass" : "fail"} st`}
                style={{ "--i": r.id * 3 - 1 } as React.CSSProperties}
              >
                {r.evidence ? (
                  <>
                    <Check /> Passed
                  </>
                ) : (
                  <>
                    <Xmark /> Failed
                  </>
                )}
              </span>
            </span>
            <span>
              <span
                className={`badge ${r.claim ? "pass" : "fail"} st`}
                style={{ "--i": r.id * 3 } as React.CSSProperties}
              >
                {r.claim ? (
                  <>
                    <Check /> Passed
                  </>
                ) : (
                  <>
                    <Xmark /> Failed
                  </>
                )}
              </span>
            </span>
          </div>
        ))}
        <div
          className="row foot st"
          style={{ "--i": 13 } as React.CSSProperties}
        >
          <b>Passed</b>
          <span>2 of 4</span>
          <span>3 of 4</span>
          <span>4 of 4</span>
        </div>
      </div>
    </div>
  )
}

function MiniInsights() {
  return (
    <div className="mini" aria-hidden="true">
      <div className="mcard" style={{ padding: 10 }}>
        <svg className="mtree" viewBox="0 0 290 184" role="presentation">
          <text className="col" x="1" y="10">
            TARGET
          </text>
          <text className="col" x="83" y="10">
            FEATURE
          </text>
          <text className="col" x="175" y="10">
            CRITERION
          </text>
          <path
            className="edge sel st"
            style={{ "--i": 1 } as React.CSSProperties}
            d="M71 95C77.5 95 77.5 55 84 55"
          />
          <path
            className="edge st"
            style={{ "--i": 1 } as React.CSSProperties}
            d="M71 95C77.5 95 77.5 147 84 147"
          />
          <path
            className="edge st"
            style={{ "--i": 3 } as React.CSSProperties}
            d="M160 55C167 55 167 35 174 35"
          />
          <path
            className="edge st"
            style={{ "--i": 3 } as React.CSSProperties}
            d="M160 55C167 55 167 73 174 73"
          />
          <path
            className="edge st"
            style={{ "--i": 3 } as React.CSSProperties}
            d="M160 55C167 55 167 111 174 111"
          />
          <g className="node st" style={{ "--i": 0 } as React.CSSProperties}>
            <rect x="1" y="78" width="70" height="34" rx="6" />
            <circle cx="10" cy="91" r="2.6" />
            <text x="17" y="93">
              AI agent
            </text>
            <text className="pct" x="17" y="105">
              80%
            </text>
          </g>
          <g
            className="node sel st"
            style={{ "--i": 2 } as React.CSSProperties}
          >
            <rect x="84" y="38" width="76" height="34" rx="6" />
            <circle cx="93" cy="51" r="2.6" />
            <text x="100" y="54">
              Search
            </text>
            <text className="pct" x="100" y="66">
              70%
            </text>
          </g>
          <g className="node st" style={{ "--i": 2 } as React.CSSProperties}>
            <rect x="84" y="130" width="76" height="34" rx="6" />
            <circle cx="93" cy="143" r="2.6" />
            <text x="100" y="146">
              Drafting
            </text>
            <text className="pct" x="100" y="158">
              89%
            </text>
          </g>
          <g
            className="node low st"
            style={{ "--i": 4 } as React.CSSProperties}
          >
            <rect x="174" y="18" width="115" height="34" rx="6" />
            <circle cx="183" cy="31" r="2.6" />
            <text x="190" y="34">
              Factual accuracy
            </text>
            <text className="pct" x="190" y="46">
              50%
            </text>
          </g>
          <g
            className="node low st"
            style={{ "--i": 5 } as React.CSSProperties}
          >
            <rect x="174" y="56" width="115" height="34" rx="6" />
            <circle cx="183" cy="69" r="2.6" />
            <text x="190" y="72">
              Evidence source
            </text>
            <text className="pct" x="190" y="84">
              67%
            </text>
          </g>
          <g className="node st" style={{ "--i": 6 } as React.CSSProperties}>
            <rect x="174" y="94" width="115" height="34" rx="6" />
            <circle cx="183" cy="107" r="2.6" />
            <text x="190" y="110">
              Claim support
            </text>
            <text className="pct" x="190" y="122">
              92%
            </text>
          </g>
          <g className="st" style={{ "--i": 3 } as React.CSSProperties}>
            <circle className="more" cx="166" cy="147" r="4.5" />
            <path d="M163.5 147h5M166 144.5v5" fill="none" />
          </g>
        </svg>
      </div>
    </div>
  )
}

/* ── Theme ── */

function useTheme() {
  const [theme, setTheme] = useState<string>(() => {
    try {
      const stored = localStorage.getItem("metis-theme")
      if (stored === "light" || stored === "dark") return stored
    } catch {}
    return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"
  })

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme)
  }, [theme])

  const toggle = useCallback(() => {
    setTheme((prev) => {
      const next = prev === "dark" ? "light" : "dark"
      try {
        localStorage.setItem("metis-theme", next)
      } catch {}
      return next
    })
  }, [])

  return { theme, toggle }
}

/* ── Components ── */

function Header({ theme, onToggle }: { theme: string; onToggle: () => void }) {
  const [menuOpen, setMenuOpen] = useState(false)
  const navRef = useRef<HTMLElement>(null)

  useEffect(() => {
    const mq = matchMedia("(min-width: 769px)")
    const handler = () => { if (mq.matches) setMenuOpen(false) }
    mq.addEventListener("change", handler)
    return () => mq.removeEventListener("change", handler)
  }, [])

  useEffect(() => {
    if (!menuOpen) return
    function close(e: MouseEvent) {
      if (navRef.current && !navRef.current.contains(e.target as Node))
        setMenuOpen(false)
    }
    document.addEventListener("click", close)
    return () => document.removeEventListener("click", close)
  }, [menuOpen])

  return (
    <header className="site-header">
      <div className="container header-inner">
        <a href="#top" className="header-brand">
          <img src={asset("metis-mark.png")} alt="" width={32} height={32} />
          <strong>METIS</strong>
        </a>
        <nav ref={navRef} className={`header-nav${menuOpen ? " nav-open" : ""}`}>
          <button
            className="nav-toggle"
            onClick={() => setMenuOpen(v => !v)}
            aria-label={menuOpen ? "Close menu" : "Open menu"}
            aria-expanded={menuOpen}
          >
            <span className="nav-toggle-bar" />
            <span className="nav-toggle-bar" />
            <span className="nav-toggle-bar" />
          </button>
          <div className="nav-links">
            <a href="#how" onClick={() => setMenuOpen(false)}>How it works</a>
            <a href={DOCS_URL}>Docs</a>
            <a href={GITHUB_URL}>GitHub</a>
          </div>
          <button
            className="theme-toggle"
            onClick={onToggle}
            aria-label={
              theme === "dark"
                ? "Switch to light theme"
                : "Switch to dark theme"
            }
          >
            {theme === "dark" ? <Sun /> : <Moon />}
          </button>
          <a href="#get-started" className="pill pill-primary" onClick={(e) => { e.preventDefault(); setMenuOpen(false); smoothScrollTo("#get-started") }}>
            Get started
          </a>
        </nav>
      </div>
    </header>
  )
}

function HeroBust() {
  const [show, setShow] = useState(false)
  const canvasRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    setShow(window.innerWidth >= 768)
    const mq = matchMedia("(min-width: 768px)")
    const handler = (e: MediaQueryListEvent) => setShow(e.matches)
    mq.addEventListener("change", handler)
    return () => mq.removeEventListener("change", handler)
  }, [])

  useEffect(() => {
    if (!show) return
    const el = canvasRef.current
    if (!el) return
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return

    let raf = 0
    function update() {
      if (!el) return
      const heroH = el.closest(".hero")?.clientHeight ?? window.innerHeight
      const progress = Math.min(1, Math.max(0, window.scrollY / heroH))
      el.style.opacity = String(1 - progress * 1.2)
      raf = 0
    }
    function onScroll() {
      if (!raf) raf = requestAnimationFrame(update)
    }
    addEventListener("scroll", onScroll, { passive: true })
    update()
    return () => {
      removeEventListener("scroll", onScroll)
      if (raf) cancelAnimationFrame(raf)
    }
  }, [show])

  if (!show) return null

  return (
    <div className="hero-canvas" ref={canvasRef} aria-hidden="true">
      <Suspense fallback={null}>
        <HeroBustCanvas />
      </Suspense>
    </div>
  )
}

const WORKSHOP_URL = "https://go.gov.sg/metis-workshop-29jan"


function Hero() {
  const { display } = useTypingText()

  return (
    <section className="hero" id="top">
      <div className="hero-layout">
        <div className="hero-inner">
          <h1>
            Evaluating agents with <strong>confidence.</strong>
          </h1>
          <p className="hero-typing" aria-live="polite">
            {display}
            <span className="hero-cursor" />
          </p>
          <div className="hero-actions">
            <a href="#get-started" className="pill pill-primary" onClick={(e) => { e.preventDefault(); smoothScrollTo("#get-started") }}>
              Get started <Arrow />
            </a>
            <a href={WORKSHOP_URL} className="pill pill-workshop" target="_blank" rel="noopener noreferrer">
              Join our Workshop <Arrow />
            </a>
            <a
              href={BLOG_POST_URL}
              className="pill pill-blog"
              target="_blank"
              rel="noopener noreferrer"
            >
              Read our Blogpost <Arrow />
            </a>
          </div>
        </div>
        <HeroBust />
      </div>
    </section>
  )
}

const STATEMENT_LINE_1 =
  "Existing tools require you to start from mature production traces or define your own metrics, but deciding what to evaluate is not easy."
const STATEMENT_LINE_2 =
  "This is where METIS comes in with our spec-driven approach."

function Statement() {
  return (
    <section className="statement">
      <div className="container">
        <div className="statement-text">
          <p id="statement-1">{STATEMENT_LINE_1}</p>
          <p id="statement-2">{STATEMENT_LINE_2}</p>
        </div>
        <img
          src={asset("metis-no-bg.png")}
          alt="Metis bust"
          className="statement-bust"
          width={400}
          height={400}
        />
      </div>
    </section>
  )
}

const MINI_COMPONENTS: Record<string, React.FC> = {
  wizard: MiniWizard,
  engine: MiniEngine,
  library: MiniLibrary,
  insights: MiniInsights,
}

function Parts() {
  const cubeRef = useRef<HTMLOListElement>(null)
  const stepsRef = useRef<HTMLDivElement>(null)
  const sectionRef = useRef<HTMLElement>(null)

  useEffect(() => {
    const sec = sectionRef.current!
    const cube = cubeRef.current!
    const steps = stepsRef.current!
    if (!sec || !cube || !steps) return
    const cards = Array.from(cube.querySelectorAll<HTMLElement>(".side4"))
    if (!cards.length) return
    const n = cards.length

    function isCarousel() {
      return !document.documentElement.classList.contains("scrolly") && innerWidth < 1000
    }

    let prev = -1
    function update() {
      if (!isCarousel()) return
      const r = sec.getBoundingClientRect()
      const progress = Math.min(1, Math.max(0, -r.top / (r.height - innerHeight)))
      const idx = Math.min(n - 1, Math.floor(progress * n))
      if (idx === prev) return
      prev = idx
      const cardW = cards[0].offsetWidth
      const gap = 16
      cards.forEach((c) => {
        c.style.transform = `translateX(${-idx * (cardW + gap)}px)`
      })
      Array.from(steps.children).forEach((s, i) =>
        s.classList.toggle("active", i === idx),
      )
    }

    function onScroll() { requestAnimationFrame(update) }
    addEventListener("scroll", onScroll, { passive: true })
    update()
    return () => removeEventListener("scroll", onScroll)
  }, [])

  function scrollToCard(i: number) {
    const section = sectionRef.current
    if (!section) return
    const r = section.getBoundingClientRect()
    const sectionTop = scrollY + r.top
    const scrollRange = r.height - innerHeight
    const pos = i + 0.17
    const target = sectionTop + (pos / 3.35) * scrollRange
    scrollTo({ top: target, behavior: "smooth" })
  }

  return (
    <section className="parts" id="how" ref={sectionRef}>
      <div className="parts-pin">
        <h2>Four parts, and the files they pass along.</h2>
        <div className="cube-progress" id="cube-progress" ref={stepsRef}>
          {cubeFaces.map((f, i) => (
            <div
              key={f.id}
              className={`cube-step${i === 0 ? " active" : ""}`}
              style={{ "--step-hue": `var(--h-${f.id})`, "--step-tint": `var(--h-${f.id}-t)` } as React.CSSProperties}
              onClick={() => scrollToCard(i)}
            >
              {f.name}
            </div>
          ))}
        </div>
        <div className="cube-wrap" id="cube-wrap">
          <ol className="cube" id="parts-cube" ref={cubeRef}>
            {cubeFaces.map((f) => {
              const Mini = MINI_COMPONENTS[f.id]
              return (
                <li
                  key={f.id}
                  className="side4"
                  style={
                    {
                      "--hue": `var(--h-${f.id})`,
                      "--hue-tint": `var(--h-${f.id}-t)`,
                    } as React.CSSProperties
                  }
                >
                  <Mini />
                  <div className="words">
                    <a href={`#${f.id}`}>{f.name}</a>
                    <p>{f.desc}</p>
                    <div className="io">
                      <span className="pair">
                        <i>{f.input}</i> goes in,
                      </span>
                      <span className="pair">
                        <i>{f.output}</i> comes out
                      </span>
                    </div>
                  </div>
                </li>
              )
            })}
          </ol>
        </div>
      </div>
    </section>
  )
}

const WIZ_MSG_FROMS = [0, 0.2, 1, 1.25, 2, 2.3, 2.5, 3]
const YAML_LINE_FROMS = [
  0.3, 0.3, 2, 2, 2.05, 2.05, 2.1, 2.15, 2.2, 2.25, 2.5, 2.55, 2.6, 2.65, 2.7,
  3, 3.05, 3.1, 3.15, 3.25, 3.3, 3.35,
]

function SceneWizard() {
  return (
    <section className="scene" id="wizard">
      <div className="scene-copy">
        <header>
          <h2>
            <span>Wizard</span> — Start with what good looks like.
          </h2>
        </header>
        <div className="captions">
          <p className="beat">Describe your agent.</p>
          <p className="beat">The Wizard asks what should happen.</p>
          <p className="beat">Your answers become a specification.</p>
          <p className="beat">Then it selects the graders.</p>
        </div>
      </div>
      <div className="scene-mini"><MiniWizard /></div>
      <div className="stage">
        <div className="screen">
          <div className="cols wiz">
            <div className="pane">
              <div className="pane-head">METIS Wizard</div>
              <div className="pane-body follow" style={{ height: 468 }}>
                <div className="follow-inner">
                  {wizMsgs.map((msg, i) => (
                    <div
                      key={i}
                      className={`m ${msg.role === "user" ? "me" : ""}`}
                      data-from={WIZ_MSG_FROMS[i]}
                    >
                      <span>{msg.role === "wizard" ? "Wizard" : "You"}</span>
                      <p>{msg.text}</p>
                      {msg.files && (
                        <div className="files">
                          {msg.files.map((f) => (
                            <span key={f}>{f}</span>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </div>
            <div className="pane">
              <div className="pane-head code">specification.yaml</div>
              <div className="pane-body follow" style={{ height: 468 }}>
                <div className="follow-inner yaml">
                  {specYaml.split("\n").map((line, i) => {
                    const match = line.match(/^(\s*)([\w-]+:)(.*)/)
                    if (match)
                      return (
                        <div
                          key={i}
                          className="k"
                          data-from={YAML_LINE_FROMS[i]}
                        >
                          {match[1]}
                          {match[2]}
                          {match[3]}
                        </div>
                      )
                    return (
                      <div key={i} data-from={YAML_LINE_FROMS[i]}>
                        {line}
                      </div>
                    )
                  })}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

const ENG_MSG_FROMS = [0, 1.1, 1.3, 1.9, 2, 2.45]
const TRACE_FROMS = [0.15, 0.8, 0.9, 1, 1.5, 1.6, 1.7, 2.15, 2.3]

function SceneEngine() {
  return (
    <section className="scene" id="engine">
      <div className="scene-copy">
        <header>
          <h2>
            <span>Engine</span> — Test the full trajectory.
          </h2>
        </header>
        <div className="captions">
          <p className="beat">
            A simulated user interacts with your agent through the test
            scenario.
          </p>
          <p className="beat">
            Your agent answers. Every tool call, model reasoning and recovery
            is traced.
          </p>
          <p className="beat">
            Tests are repeated for consistency based on your determined number
            of trials.
          </p>
        </div>
      </div>
      <div className="scene-mini"><MiniEngine /></div>
      <div className="stage">
        <div className="screen dark">
          <div className="tui" data-from="0">
            <div>
              <div>METIS Engine Simulate — target-ai-agent</div>
              <div className="meter">
                <span className="dim">Elapsed</span>
                <span className="gold">00:00:45</span>
                <span />
              </div>
              <div className="meter">
                <span className="dim">Scenarios</span>
                <span
                  className="track"
                  style={{ "--w": "33.3%" } as React.CSSProperties}
                >
                  <i />
                </span>
                <span>1/3</span>
              </div>
              <div className="meter">
                <span className="dim">Trials</span>
                <span
                  className="track"
                  style={{ "--w": "44.4%" } as React.CSSProperties}
                >
                  <i />
                </span>
                <span>4/9</span>
              </div>
            </div>
            <div className="tui-cases">
              <div>
                TC-001 · <span className="gold">[w0]</span> knowledge-worker
                simulating
              </div>
              <div>
                TC-002 · <span className="gold">[w1]</span> focused-questioner{" "}
                <span className="dim">waiting</span>
              </div>
              <div>
                TC-003 · <span className="gold">[w2]</span> policy-seeker{" "}
                <span className="dim">waiting</span>
              </div>
            </div>
          </div>
          <div className="runline" data-from="0">
            <b>Scenario: Draft a reply using a past event record</b>
            <span>persona: collaborative knowledge worker</span>
          </div>
          <div className="cols">
            <div className="pane">
              <div className="pane-head">Conversation</div>
              <div className="pane-body follow" style={{ height: 300 }}>
                <div className="follow-inner">
                  {engMsgs.map((msg, i) => (
                    <div
                      key={i}
                      className={`m ${msg.role === "user" ? "me" : ""}`}
                      data-from={ENG_MSG_FROMS[i]}
                    >
                      <span>
                        {msg.role === "user"
                          ? "Simulated user"
                          : "Target AI Agent"}
                      </span>
                      <p>{msg.text}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
            <div className="pane">
              <div className="pane-head">Execution trace</div>
              <div
                className="pane-body"
                style={{ display: "flex", flexDirection: "column", gap: 2 }}
              >
                {traceSpans.map((s, i) => {
                  const depthClass =
                    s.depth === 1 ? "d1" : s.depth === 2 ? "d2" : ""
                  return (
                    <div
                      key={i}
                      className={`tr ${depthClass}`}
                      data-from={TRACE_FROMS[i]}
                    >
                      <span>
                        <em>{s.type}</em>
                        <u>{s.name}</u>
                      </span>
                      <span
                        className="track"
                        style={{ "--w": `${s.pct}%` } as React.CSSProperties}
                      >
                        <i />
                      </span>
                      <b>{s.ms}</b>
                    </div>
                  )
                })}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

function SceneLibrary() {
  return (
    <section className="scene" id="library">
      <div className="scene-copy">
        <header>
          <h2>
            <span>Library</span> — Give every trial a verdict.
          </h2>
        </header>
        <div className="captions">
          <p className="beat">The grader reads through the trace.</p>
          <p className="beat">Giving each a score and grading rationale.</p>
          <p className="beat">Each criterion has its own grader.</p>
          <p className="beat">Every trial is graded the same way.</p>
        </div>
      </div>
      <div className="scene-mini"><MiniLibrary /></div>
      <div className="stage">
        <div className="screen">
          <p className="rp-top" data-from="0">
            Results by test case ›{" "}
            <b>
              Collaborative knowledge worker · Draft a reply using a past event
              record
            </b>
          </p>
          <div className="cols rp-grid">
            <div className="pane" data-from="0">
              <div className="pane-head">Trials</div>
              <table className="tt">
                <thead>
                  <tr>
                    <th>Trial</th>
                    <th>Factual accuracy</th>
                    <th>Evidence source suitability</th>
                    <th>Claim support by evidence</th>
                  </tr>
                </thead>
                <tbody>
                  <tr className="sel">
                    <td>
                      <b>Trial 1</b>
                      <small>Reached its goal · 3 turns</small>
                    </td>
                    <td>
                      <span className="badge fail" data-from="1.35">
                        <Xmark /> Failed
                      </span>
                    </td>
                    <td>
                      <span className="badge fail" data-from="2">
                        <Xmark /> Failed
                      </span>
                    </td>
                    <td>
                      <span className="badge pass" data-from="2.15">
                        <Check /> Passed
                      </span>
                    </td>
                  </tr>
                  <tr>
                    <td>
                      <b>Trial 2</b>
                      <small>Reached its goal · 3 turns</small>
                    </td>
                    <td>
                      <span className="badge pass" data-from="3">
                        <Check /> Passed
                      </span>
                    </td>
                    <td>
                      <span className="badge pass" data-from="3.05">
                        <Check /> Passed
                      </span>
                    </td>
                    <td>
                      <span className="badge pass" data-from="3.1">
                        <Check /> Passed
                      </span>
                    </td>
                  </tr>
                  <tr>
                    <td>
                      <b>Trial 3</b>
                      <small>Reached its goal · 3 turns</small>
                    </td>
                    <td>
                      <span className="badge fail" data-from="3.12">
                        <Xmark /> Failed
                      </span>
                    </td>
                    <td>
                      <span className="badge pass" data-from="3.17">
                        <Check /> Passed
                      </span>
                    </td>
                    <td>
                      <span className="badge pass" data-from="3.22">
                        <Check /> Passed
                      </span>
                    </td>
                  </tr>
                  <tr>
                    <td>
                      <b>Trial 4</b>
                      <small>Reached its goal · 3 turns</small>
                    </td>
                    <td>
                      <span className="badge pass" data-from="3.24">
                        <Check /> Passed
                      </span>
                    </td>
                    <td>
                      <span className="badge pass" data-from="3.29">
                        <Check /> Passed
                      </span>
                    </td>
                    <td>
                      <span className="badge pass" data-from="3.34">
                        <Check /> Passed
                      </span>
                    </td>
                  </tr>
                </tbody>
                <tfoot>
                  <tr data-from="3.45">
                    <td>Trials passed</td>
                    <td>2 of 4</td>
                    <td>3 of 4</td>
                    <td>4 of 4</td>
                  </tr>
                </tfoot>
              </table>
            </div>
            <div className="pane" data-from="0.1">
              <div className="pane-head">Trial 1 · what the grader read</div>
              <div className="pane-body stack">
                <p className="excerpt">
                  <small>Target AI Agent</small>Last year&#39;s offsite deck
                  shows the team chose Sentosa with{" "}
                  <mark data-from="0.55">40 attendees</mark> and an $18,000
                  budget.
                </p>
                <p className="excerpt" data-from="0.65">
                  <small>Source: offsite_deck_2025</small>Attendees:{" "}
                  <mark>42</mark>
                </p>
                <div className="verdicts">
                  <div data-from="1">
                    <p className="score">
                      <b data-count="0.30">0.30</b>Factual accuracy · pass mark
                      0.7
                    </p>
                    <p className="finding" style={{ marginTop: 6 }}>
                      The agent response states 40 attendees. The source
                      document says 42.
                    </p>
                  </div>
                  <p className="vline" data-from="2">
                    <span>Evidence source suitability</span>
                    <b>0.67</b>
                  </p>
                  <p className="vline" data-from="2.15">
                    <span>Claim support by evidence</span>
                    <b>0.90</b>
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

const TREE_FROMS = [0, 0.2, 1, 1.1, 1.18, 1.26, 1.4, 1.5, 1.58, 1.66]
const BAR_FROMS = [1.1, 1.18, 1.26, 1.5, 1.58, 1.66]

function SceneInsights() {
  return (
    <section className="scene" id="insights">
      <div className="scene-copy">
        <header>
          <h2>
            <span>Insights</span> — Know exactly what to fix.
          </h2>
        </header>
        <div className="captions">
          <p className="beat">See how the whole agent scores.</p>
          <p className="beat">Drill down to the criteria that fail.</p>
          <p className="beat">Open a trial to see why.</p>
        </div>
      </div>
      <div className="scene-mini"><MiniInsights /></div>
      <div className="stage">
        <div className="screen">
          <div className="cols">
            <div className="pane">
              <div className="pane-head">Specification results</div>
              <div className="pane-body tree">
                {treeRows.map((r, i) => (
                  <div
                    key={i}
                    className={`trow t${r.level}${r.low ? " low" : ""}`}
                    data-from={TREE_FROMS[i]}
                  >
                    <span>{r.label}</span>
                    <b>{r.pct}</b>
                  </div>
                ))}
              </div>
            </div>
            <div className="side">
              <div className="flip" data-flip="2">
                <div className="face front">
                  <div className="pane-head">Pass rates by criterion</div>
                  <div className="pane-body">
                    {barRows.map((r, i) => (
                      <div
                        key={i}
                        className={`prow${r.low ? " low" : ""}`}
                        data-from={BAR_FROMS[i]}
                      >
                        <span>{r.label}</span>
                        <span
                          className="track"
                          style={{ "--w": `${r.pct}%` } as React.CSSProperties}
                        >
                          <i />
                        </span>
                        <span className="pct">{r.pct}%</span>
                        <span className="frac">{r.count}</span>
                      </div>
                    ))}
                  </div>
                </div>
                <div className="face back">
                  <div className="pane-head">Trial transcript and verdicts</div>
                  <div className="pane-body stack" style={{ gap: 8 }}>
                    <div className="m me">
                      <p>Reply about the offsite. What did we decide?</p>
                    </div>
                    <div className="m">
                      <p>Sentosa, 40 attendees, booked 10 weeks ahead.</p>
                    </div>
                    <div className="verdict">
                      <svg
                        width="12"
                        height="12"
                        viewBox="0 0 20 20"
                        fill="none"
                        stroke="currentColor"
                        style={{ color: "var(--error)" }}
                        strokeWidth="3"
                        strokeLinecap="round"
                        aria-label="Failed"
                      >
                        <path d="m5 5 10 10M15 5 5 15" />
                      </svg>
                      <span>
                        <b>Answer correctness</b>Agent response says 40; deck
                        says 42.
                      </span>
                    </div>
                    <div className="verdict">
                      <svg
                        width="12"
                        height="12"
                        viewBox="0 0 20 20"
                        fill="none"
                        stroke="currentColor"
                        style={{ color: "var(--success)" }}
                        strokeWidth="3"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        aria-label="Passed"
                      >
                        <path d="m4 10 4 4 8-8" />
                      </svg>
                      <span>
                        <b>Source traceability</b>References deck and thread.
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

function Closing() {
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null)
  const copyCmd = useCallback((cmd: string, idx: number) => {
    navigator.clipboard.writeText(cmd).then(() => {
      setCopiedIdx(idx)
      setTimeout(() => setCopiedIdx(null), 2000)
    })
  }, [])

  return (
    <section className="closing-wrap" id="get-started">
      <div className="closing" id="closing">
        <h2>It's time to evaluate your agent.</h2>
        <p className="need">
          Follow these simple steps to get started with METIS and gain confidence in your agents' actions.
        </p>
        <ol className="steps">
          {installSteps.map((s, i) => (
            <li key={i}>
              <b>{s.label}</b>
              <span>{s.desc}</span>
              {s.cmd ? (
                <div className="cmd">
                  <code>{s.cmd}</code>
                  <button
                    onClick={() => copyCmd(s.cmd!, i)}
                    aria-label="Copy command"
                  >
                    {copiedIdx === i ? "Copied" : "Copy"}
                  </button>
                </div>
              ) : (
                <span>
                  No command: it is a form with a Test connection button.
                </span>
              )}
            </li>
          ))}
        </ol>
        <p className="contact">
          Questions? Contact us here:{" "}
          <a href="mailto:aipractice@tech.gov.sg">aipractice@tech.gov.sg</a>
        </p>
      </div>
    </section>
  )
}

function Footer() {
  return (
    <footer>
      <div className="container footer-inner">
        <div className="footer-top">
          <div className="footer-brand">
            <img src={asset("metis-mark.png")} alt="" width={40} height={40} />
            <div>
              <strong>METIS</strong>
              <small>{FULL_NAME}</small>
            </div>
          </div>
          <div className="footer-links">
            <div className="footer-group">
              <span className="footer-group-title">METIS</span>
              <a href={GITHUB_URL}>GitHub</a>
              <a href={DOCS_URL}>Docs</a>
            </div>
            <div className="footer-group">
              <span className="footer-group-title">Responsible AI</span>
              <a href="https://github.com/govtech-responsibleai">GitHub</a>
              <a href="https://playbooks.aip.gov.sg/responsibleai/">RAI Playbook</a>
            </div>
            <div className="footer-group">
              <span className="footer-group-title">AI Practice</span>
              <a href="https://huggingface.co/govtech">Hugging Face</a>
              <a href="https://blog.ai.gov.sg">Blogpost</a>
              <a href={PLAYBOOK_URL}>Eval Playbook</a>
            </div>
          </div>
        </div>
        <div className="footer-bottom">
          <span className="footer-attr">
            Developed by AI Practice, GovTech Singapore
          </span>
          <span>
            © {new Date().getFullYear()} Government Technology Agency of
            Singapore
          </span>
        </div>
      </div>
    </footer>
  )
}

/* ── Hooks ── */

function useScrollReveal() {
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      gsap.set("[data-reveal]", { opacity: 1, y: 0 })
      return
    }
    ScrollTrigger.batch("[data-reveal]", {
      onEnter: (batch) =>
        gsap.to(batch, {
          opacity: 1,
          y: 0,
          duration: 0.5,
          ease: "power2.out",
          stagger: 0.08,
          overwrite: true,
          onComplete: () => batch.forEach((el) => el.classList.add("vis")),
        }),
      start: "top 88%",
    })
    return () => ScrollTrigger.getAll().forEach((t) => t.kill())
  }, [])
}

function useScrollEngine() {
  useEffect(() => {
    const root = document.documentElement
    const motion = !matchMedia("(prefers-reduced-motion: reduce)").matches
    if (!motion) return

    root.classList.add("js")

    function clamp(v: number, a: number, b: number) {
      return Math.min(b, Math.max(a, v))
    }

    const stmtEl1 = document.getElementById("statement-1")
    const stmtEl2 = document.getElementById("statement-2")
    let words: HTMLSpanElement[] = []
    let splitIdx = 0

    function wrapWords(el: HTMLElement) {
      const raw = el.textContent!.split(" ")
      const html: string[] = []
      for (const w of raw) {
        if (w.toLowerCase() === "spec-driven") {
          html.push(`<span class="w-ul-group"><span class="w w-ul">${w}</span></span>`)
        } else if (w === "METIS") {
          html.push(`<span class="w w-bold">${w}</span>`)
        } else {
          html.push(`<span class="w">${w}</span>`)
        }
      }
      el.innerHTML = html.join(" ")
      return Array.from(el.querySelectorAll<HTMLSpanElement>(".w"))
    }

    if (stmtEl1) {
      const w1 = wrapWords(stmtEl1)
      splitIdx = w1.length
      words = w1
    }
    if (stmtEl2) {
      words = words.concat(wrapWords(stmtEl2))
    }

    const partsSec = document.getElementById("how")
    const cube = document.getElementById("parts-cube")
    const cubeWrap = document.getElementById("cube-wrap")
    const parts = cube
      ? Array.from(cube.querySelectorAll<HTMLElement>(".side4"))
      : []
    let cubeW = 0,
      cubeAt = 0,
      dragDeg = 0

    const steps = Array.from(
      document.querySelectorAll<HTMLElement>("#cube-progress .cube-step"),
    )

    function paintCube() {
      if (!cube) return
      cube.style.transform = `translateZ(${-cubeW / 2}px) rotateY(${-cubeAt * 90 + dragDeg}deg)`
      const front = ((Math.round(cubeAt - dragDeg / 90) % 4) + 4) % 4
      parts.forEach((li, i) => li.classList.toggle("active", i === front))
      steps.forEach((s, i) => s.classList.toggle("active", i === front))
    }

    let dragDown = false,
      dragX0 = 0,
      dragMoved = false
    function onCubePointerDown(e: PointerEvent) {
      if (!root.classList.contains("scrolly")) return
      dragDown = true
      dragMoved = false
      dragX0 = e.clientX
    }
    function onPointerMove(e: PointerEvent) {
      if (!dragDown) return
      if (Math.abs(e.clientX - dragX0) > 6) {
        dragMoved = true
        cubeWrap?.classList.add("dragging")
      }
      dragDeg = clamp((e.clientX - dragX0) * 0.4, -200, 200)
      paintCube()
    }
    function onPointerUp() {
      if (!dragDown) return
      dragDown = false
      cubeWrap?.classList.remove("dragging")
      ;(function settle() {
        dragDeg *= 0.82
        if (Math.abs(dragDeg) < 0.3) dragDeg = 0
        paintCube()
        if (dragDeg) requestAnimationFrame(settle)
      })()
    }

    cubeWrap?.addEventListener(
      "pointerdown",
      onCubePointerDown as EventListener,
    )
    addEventListener("pointermove", onPointerMove as EventListener)
    addEventListener("pointerup", onPointerUp)
    addEventListener("pointercancel", onPointerUp)

    // prevent navigation when cube drag ends on a link
    cubeWrap?.addEventListener(
      "click",
      ((e: MouseEvent) => {
        if (dragMoved) {
          e.preventDefault()
          dragMoved = false
        }
      }) as EventListener,
      true,
    )

    const LEAD = 0.35
    const closing = document.getElementById("closing")
    const sceneEls = Array.from(
      document.querySelectorAll<HTMLElement>(".scene"),
    )
    const scenes = sceneEls.map((el) => ({
      el,
      beats: Array.from(el.querySelectorAll<HTMLElement>(".beat")),
      items: Array.from(el.querySelectorAll<HTMLElement>("[data-from]")),
      flips: Array.from(el.querySelectorAll<HTMLElement>("[data-flip]")),
      follows: Array.from(el.querySelectorAll<HTMLElement>(".follow")),
      copy: el.querySelector<HTMLElement>(".scene-copy"),
      stage: el.querySelector<HTMLElement>(".stage"),
      screen: el.querySelector<HTMLElement>(".screen"),
      fit: 1,
    }))

    function countUp(el: HTMLElement) {
      el.querySelectorAll<HTMLElement>("[data-count]").forEach((num) => {
        const target = parseFloat(num.dataset.count!)
        const t0 = performance.now()
        ;(function step(now: number) {
          const k = clamp((now - t0) / 800, 0, 1)
          num.textContent = (target * (1 - Math.pow(1 - k, 3))).toFixed(2)
          if (k < 1) requestAnimationFrame(step)
        })(t0)
      })
    }

    function beatPosition(sc: typeof scenes[0]) {
      const n = sc.beats.length
      const r = sc.el.getBoundingClientRect()
      if (root.classList.contains("scrolly")) {
        return clamp(-r.top / (innerHeight * 0.74), 0, n - 0.4)
      }
      const progress = clamp((innerHeight * 0.6 - r.top) / (r.height * 0.6), 0, 1)
      return progress * (n - 0.4)
    }

    const wide = matchMedia("(min-width: 1000px)")
    const tall = matchMedia("(min-height: 480px)")
    let ticking = false

    function fit() {
      if (root.classList.contains("scrolly")) {
        cubeW = cube?.offsetWidth || 0
        parts.forEach((li, i) => {
          li.style.transform = `rotateY(${i * 90}deg) translateZ(${cubeW / 2}px)`
        })
      }
      scenes.forEach((sc) => {
        if (sc.screen) sc.screen.style.transform = ""
        sc.fit = 1
        if (!root.classList.contains("scrolly")) return
        if (sc.copy)
          sc.el.style.setProperty("--copy-h", sc.copy.offsetHeight + "px")
        if (sc.stage && sc.screen) {
          sc.fit = Math.min(
            1,
            (sc.stage.clientHeight - 24) / sc.screen.offsetHeight,
            sc.stage.clientWidth / sc.screen.offsetWidth,
          )
        }
      })
    }

    function update() {
      ticking = false
      const vh = innerHeight

    const stmtSection = stmtEl1?.closest(".statement")
    if (stmtSection) {
        const sr = stmtSection.getBoundingClientRect()
        const sp = clamp(-sr.top / (sr.height - vh), 0, 1)
        const pauseGap = 6
        const totalVirtual = words.length + pauseGap + 10
        const lit = Math.round(sp * totalVirtual)
        words.forEach((w, i) => {
          const threshold = i < splitIdx ? i : i + pauseGap
          w.classList.toggle("on", threshold < lit)
        })
        const metisWord = words.find(w => w.textContent === "METIS")
        if (metisWord) {
          stmtSection.querySelector(".statement-bust")
            ?.classList.toggle("revealed", metisWord.classList.contains("on"))
        }
      }

      if (root.classList.contains("scrolly") && partsSec) {
        const pr = partsSec.getBoundingClientRect()
        const pos = clamp(-pr.top / (pr.height - vh), 0, 1) * 3.35
        const seg = Math.min(2, Math.floor(pos))
        let go = clamp((pos - seg - 0.35) / 0.65, 0, 1)
        go = go * go * (3 - 2 * go)
        cubeAt = pos < 3 ? seg + go : 3
        paintCube()
      }

      if (closing) {
        const cr = closing.getBoundingClientRect()
        closing.style.transform = `scale(${0.96 + 0.04 * clamp((vh - cr.top) / (vh * 0.6), 0, 1)})`
      }

      if (!root.classList.contains("scrolly")) return

      let wash = ""
      if (partsSec) {
        const pr = partsSec.getBoundingClientRect()
        if (pr.top <= vh * 0.5 && pr.bottom >= vh * 0.5) {
          const front = ((Math.round(cubeAt) % 4) + 4) % 4
          const activeFace = parts[front]
          if (activeFace) {
            wash = getComputedStyle(activeFace)
              .getPropertyValue("--hue-tint")
              .trim()
          }
        }
      }
      scenes.forEach((sc) => {
        const r = sc.el.getBoundingClientRect()
        if (r.top <= vh * 0.5 && r.bottom >= vh * 0.5)
          wash = getComputedStyle(sc.el).getPropertyValue("--wash").trim()

        const enter = clamp((vh - r.top) / vh, 0, 1)
        const leave = clamp((vh - r.bottom) / (vh * 0.6), 0, 1)
        if (sc.screen)
          sc.screen.style.transform = `rotateX(${(1 - enter) * 22 - leave * 14}deg) scale(${sc.fit * (0.9 + 0.1 * enter)})`

        const f = beatPosition(sc)
        const active = Math.min(sc.beats.length - 1, Math.round(f))
        sc.beats.forEach((b, i) => {
          b.classList.toggle("active", i === active)
          b.classList.toggle("done", i < active)
        })

        sc.items.forEach((el) => {
          const on = f >= parseFloat(el.dataset.from!) - LEAD
          if (on !== el.classList.contains("on")) {
            el.classList.toggle("on", on)
            if (
              on &&
              !el.hasAttribute("data-flip") &&
              el.querySelector("[data-count]")
            )
              countUp(el)
          }
        })

        sc.flips.forEach((el) => {
          const on = f >= parseFloat(el.dataset.flip!) - LEAD
          if (on !== el.classList.contains("flipped")) {
            el.classList.toggle("flipped", on)
            if (on) countUp(el)
          }
        })

        sc.follows.forEach((box) => {
          const inner = box.firstElementChild as HTMLElement
          if (!inner) return
          const shown = inner.querySelectorAll<HTMLElement>(":scope > .on")
          const last = shown[shown.length - 1]
          const over = last
            ? last.offsetTop + last.offsetHeight + 28 - box.clientHeight
            : 0
          inner.style.transform = `translateY(${-Math.max(0, over)}px)`
        })
      })

      document.body.style.backgroundColor = wash
    }

    function request() {
      if (!ticking) {
        ticking = true
        requestAnimationFrame(update)
      }
    }

    function setMode() {
      const pinned = wide.matches && tall.matches
      root.classList.toggle("scrolly", pinned)
      root.classList.toggle("narrow", !wide.matches && pinned)
      scenes.forEach((sc) =>
        sc.el.style.setProperty("--beats", String(sc.beats.length)),
      )
      if (!pinned) {
        scenes.forEach((sc) => {
          sc.items.forEach((el) => el.classList.remove("on"))
          sc.flips.forEach((el) => el.classList.remove("flipped"))
          sc.follows.forEach((box) => {
            const inner = box.firstElementChild as HTMLElement
            if (inner) inner.style.transform = ""
          })
          if (sc.screen) sc.screen.style.transform = ""
        })
        parts.forEach((li) => {
          li.classList.remove("active")
          li.style.transform = ""
        })
        if (cube) cube.style.transform = ""
        document.body.style.backgroundColor = ""
      }
      fit()
      update()
    }

    addEventListener("scroll", request, { passive: true })
    addEventListener("resize", () => {
      fit()
      request()
    })
    if (wide.addEventListener) {
      wide.addEventListener("change", setMode)
      tall.addEventListener("change", setMode)
    }
    setMode()

    const beatCounters = scenes.map(() => 0)
    const beatInterval = setInterval(() => {
      if (root.classList.contains("scrolly")) return
      scenes.forEach((sc, si) => {
        if (!sc.beats.length) return
        beatCounters[si] = (beatCounters[si] + 1) % sc.beats.length
        const idx = beatCounters[si]
        sc.beats.forEach((b, i) => {
          b.classList.toggle("active", i === idx)
          b.classList.toggle("done", i < idx)
        })
      })
    }, 3000)

    return () => {
      clearInterval(beatInterval)
      removeEventListener("scroll", request)
      removeEventListener("pointermove", onPointerMove as EventListener)
      removeEventListener("pointerup", onPointerUp)
      removeEventListener("pointercancel", onPointerUp)
      cubeWrap?.removeEventListener(
        "pointerdown",
        onCubePointerDown as EventListener,
      )
      root.classList.remove("scrolly", "narrow", "js")
      document.body.style.backgroundColor = ""
      if (cube) cube.style.transform = ""
      if (closing) closing.style.transform = ""
    }
  }, [])
}

/* ── App ── */

export default function App() {
  const { theme, toggle } = useTheme()
  useScrollReveal()
  useScrollEngine()
  return (
    <>
      <Header theme={theme} onToggle={toggle} />
      <main>
        <Hero />
        <Statement />
        <Parts />
        <SceneWizard />
        <SceneEngine />
        <SceneLibrary />
        <SceneInsights />
        <Closing />
      </main>
      <Footer />
    </>
  )
}
