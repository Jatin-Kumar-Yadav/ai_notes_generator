import { useState } from "react";
import type { FormEvent } from "react";
import { ArrowRight, Braces, Check, ChevronRight, CirclePlay, Clock3, Code2, Eye, FileText, FlaskConical, GraduationCap, Home, Layers3, Menu, Mic2, MonitorPlay, MousePointer2, ScanLine, Sparkles, AlertTriangle, X } from "lucide-react";
import "./landing.css";

const demos = {
  Maths: {
    label: "Linear equations",
    time: "00:12 — 00:20",
    visual: "2x + 5 = 15",
    result: "2x = 10  →  x = 5",
    accent: "Subtract 5 from both sides to isolate the term with x.",
  },
  Programming: {
    label: "JavaScript arrays",
    time: "03:42 — 03:56",
    visual: "const result = items.map(fn)",
    result: "map() returns a new array",
    accent: "The original array stays unchanged while fn runs for every item.",
  },
  Science: {
    label: "Newton’s second law",
    time: "07:18 — 07:31",
    visual: "F = m × a",
    result: "a = F / m",
    accent: "Acceleration grows with force and decreases as mass increases.",
  },
};

const steps = [
  {
    title: "Paste a YouTube link",
    copy: "Drop in any lecture, tutorial, or recorded class.",
    icon: MousePointer2,
  },
  {
    title: "AI listens and watches",
    copy: "Speech, slides, equations, code, and diagrams are understood together.",
    icon: Eye,
  },
  {
    title: "Aligns speech with visuals",
    copy: "Every explanation is matched to what was on screen at that moment.",
    icon: Layers3,
  },
  {
    title: "Get structured notes",
    copy: "Receive clear chapters, key points, formulas, and exact timestamps.",
    icon: FileText,
  },
];

function Logo({ light = false }: { light?: boolean }) {
  return (
    <a className={`logo ${light ? "logo-light" : ""}`} href="#home" aria-label="NoteSense home">
      <span className="logo-mark">
        <Sparkles size={17} />
      </span>
      <span>NoteSense</span>
    </a>
  );
}

function VideoInput({ dark = false, onGenerate }: { dark?: boolean; onGenerate: (url: string) => void }) {
  const [url, setUrl] = useState("");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onGenerate(url.trim());
  };
  return (
    <form className={`url-form ${dark ? "url-form-dark" : ""}`} onSubmit={submit}>
      <CirclePlay size={21} />
      <input
        aria-label="YouTube video URL"
        value={url}
        onChange={(event) => setUrl(event.target.value)}
        placeholder="Paste a YouTube link…"
      />
      <button type="submit" className="primary-button">
        Generate <ArrowRight size={17} />
      </button>
    </form>
  );
}

function LandingPage() {
  const [demo, setDemo] = useState<keyof typeof demos>("Maths");
  const [activeStep, setActiveStep] = useState(0);
  const [menuOpen, setMenuOpen] = useState(false);

  const openSignIn = () => {
    setMenuOpen(false);
    window.location.assign("/?workspace=entry");
  };

  return (
    <div className="site-shell">
      <header className="navbar">
        <Logo />
        <nav className={menuOpen ? "nav-links nav-open" : "nav-links"} aria-label="Main navigation">
          <a href="#home" onClick={() => setMenuOpen(false)}>
            Home
          </a>
          <a href="#how" onClick={() => setMenuOpen(false)}>
            How it works
          </a>
          <a href="#features" onClick={() => setMenuOpen(false)}>
            Features
          </a>
          <a href="#evaluation" onClick={() => setMenuOpen(false)}>
            Evaluation
          </a>
          <a href="/?workspace=about" onClick={() => setMenuOpen(false)}>
            About
          </a>
        </nav>
        <div className="nav-actions">
          <button className="text-button" onClick={openSignIn}>
            Sign in
          </button>
          <button className="primary-button nav-cta" onClick={openSignIn}>
            Try it free <ArrowRight size={16} />
          </button>
          <button
            className="icon-button menu-button"
            onClick={() => setMenuOpen(!menuOpen)}
            aria-label="Toggle navigation"
          >
            {menuOpen ? <X size={20} /> : <Menu size={20} />}
          </button>
        </div>
      </header>

      <main>
        <section className="hero dark-band" id="home">
          <div className="orb orb-one" />
          <div className="orb orb-two" />
          <div className="hero-content reveal">
            <div className="eyebrow dark-eyebrow">
              <Sparkles size={14} /> Watches lectures, not just listens
            </div>
            <h1>
              Turn any lecture video into <span>smart notes</span>
            </h1>
            <p className="hero-copy">
              NoteSense understands what your teacher says and what appears on screen—then turns
              both into notes that actually make sense.
            </p>
            <VideoInput dark onGenerate={(url) => window.location.assign("/?workspace=new" + (url ? "&url=" + encodeURIComponent(url) : ""))} />
            <div className="trust-line">
              <span>
                <Check size={14} /> Free to try
              </span>
              <span>
                <Check size={14} /> No card needed
              </span>
              <span>
                <Check size={14} /> Notes in minutes
              </span>
            </div>
          </div>

          <div className="product-stage">
            <div className="float-chip chip-formula">
              <ScanLine size={15} /> Formula <b>96%</b>
            </div>
            <div className="float-chip chip-solution">
              <Check size={15} /> Solution <b>94%</b>
            </div>
            <div className="float-chip chip-time">
              <Clock3 size={15} /> 00:12–00:20
            </div>
            <div className="browser">
              <div className="browser-bar">
                <div className="traffic">
                  <i />
                  <i />
                  <i />
                </div>
                <div className="browser-title">notesense.app / workspace</div>
                <div className="browser-avatar">J</div>
              </div>
              <div className="workspace">
                <aside className="mock-sidebar">
                  <div className="mock-logo">
                    <Sparkles size={15} />
                  </div>
                  <span className="side-active">
                    <FileText size={17} />
                  </span>
                  <span>
                    <Clock3 size={17} />
                  </span>
                  <span>
                    <Layers3 size={17} />
                  </span>
                </aside>
                <div className="video-pane">
                  <div className="video-meta">
                    <span>Algebra fundamentals</span>
                    <small>04:18 / 12:42</small>
                  </div>
                  <div className="chalkboard">
                    <span className="teacher-dot" />
                    <div className="equation">
                      <small>Solve for x</small>
                      <strong>2x + 5 = 15</strong>
                      <div>
                        <span>− 5</span>
                        <span>− 5</span>
                      </div>
                      <strong className="equation-result">2x = 10</strong>
                    </div>
                  </div>
                  <div className="video-progress">
                    <span />
                  </div>
                </div>
                <div className="notes-pane">
                  <div className="notes-top">
                    <span>Generated notes</span>
                    <span className="complete">
                      <Check size={12} /> Complete
                    </span>
                  </div>
                  <h3>Solving linear equations</h3>
                  <div className="note-block">
                    <span className="step-badge">Step 1</span>
                    <p>Subtract 5 from both sides to isolate the variable term.</p>
                    <code>2x + 5 − 5 = 15 − 5</code>
                  </div>
                  <div className="note-block">
                    <span className="step-badge">Step 2</span>
                    <p>Divide both sides by 2 to solve for x.</p>
                    <code>2x ÷ 2 = 10 ÷ 2 → x = 5</code>
                  </div>
                  <div className="key-point">
                    <Sparkles size={14} />
                    <span>
                      <b>Key point</b> Do the same operation on both sides.
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="subject-strip">
          <div className="container subject-inner">
            <p>Built for students who learn from YouTube</p>
            <div className="subject-chips">
              <span>
                <span>∑</span> Maths
              </span>
              <span>
                <Braces size={15} /> Reasoning
              </span>
              <span>
                <Code2 size={15} /> Programming
              </span>
              <span>
                <MonitorPlay size={15} /> CS
              </span>
              <span>
                <FlaskConical size={15} /> Science
              </span>
            </div>
          </div>
        </section>

        <section className="problem section-light" id="evaluation">
          <div className="container">
            <div className="section-heading centered reveal">
              <div className="eyebrow">The missing context</div>
              <h2>Transcripts miss half the lesson.</h2>
              <p>
                Words alone can’t capture an equation being solved, a diagram being drawn, or code
                changing line by line.
              </p>
            </div>
            <div className="comparison reveal">
              <article className="comparison-card transcript-card">
                <div className="comparison-label">
                  <Mic2 size={17} /> Transcript only
                </div>
                <div className="waveform muted-wave">
                  <i />
                  <i />
                  <i />
                  <i />
                  <i />
                  <i />
                  <i />
                  <i />
                  <i />
                </div>
                <blockquote>“Now subtract 5 from both sides.”</blockquote>
                <div className="missing-zone">
                  <span />
                  <span className="missing-tag">Missing visual</span>
                </div>
                <small>The equation is never captured</small>
              </article>
              <div className="connector">
                <span>+</span>
              </div>
              <article className="comparison-card sense-card">
                <div className="comparison-label">
                  <Eye size={17} /> NoteSense
                </div>
                <div className="waveform">
                  <i />
                  <i />
                  <i />
                  <i />
                  <i />
                  <i />
                  <i />
                  <i />
                  <i />
                </div>
                <blockquote>“Now subtract 5 from both sides.”</blockquote>
                <code>
                  2x + 5 = 15 <ArrowRight size={18} /> 2x = 10
                </code>
                <div className="matched">
                  <Check size={15} /> Speech and screen matched
                </div>
              </article>
            </div>
          </div>
        </section>

        <section className="how dark-band" id="how">
          <div className="orb orb-three" />
          <div className="container how-grid">
            <div className="how-copy">
              <div className="eyebrow dark-eyebrow">How it works</div>
              <h2>From lecture to clarity, in four steps.</h2>
              <div className="steps">
                {steps.map((step, index) => {
                  const Icon = step.icon;
                  return (
                    <button
                      key={step.title}
                      className={`step ${activeStep === index ? "active" : ""}`}
                      onClick={() => setActiveStep(index)}
                    >
                      <span className="step-number">0{index + 1}</span>
                      <span className="step-text">
                        <b>{step.title}</b>
                        <small>{step.copy}</small>
                      </span>
                      <ChevronRight size={19} />
                    </button>
                  );
                })}
              </div>
            </div>
            <div className="step-visual">
              <div className="visual-top">
                <span>
                  <i /> NoteSense AI
                </span>
                <small>Step {activeStep + 1} of 4</small>
              </div>
              <div className="visual-core" key={activeStep}>
                {(() => {
                  const ActiveIcon = steps[activeStep].icon;
                  return <ActiveIcon size={42} />;
                })()}
                <h3>{steps[activeStep].title}</h3>
                <p>{steps[activeStep].copy}</p>
                <div className="process-lines">
                  <span />
                  <span />
                  <span />
                </div>
              </div>
              <div className="visual-footer">
                {steps.map((_, index) => (
                  <i key={index} className={index <= activeStep ? "done" : ""} />
                ))}
              </div>
            </div>
          </div>
        </section>

        <section className="features section-light" id="features">
          <div className="container">
            <div className="section-heading reveal">
              <div className="eyebrow">Built for deeper learning</div>
              <h2>It sees what the transcript can’t.</h2>
              <p>Every signal from a lecture is turned into useful, connected study material.</p>
            </div>
            <div className="bento">
              <article className="feature-card transcript-feature">
                <span className="feature-icon">
                  <Clock3 size={20} />
                </span>
                <h3>Timestamped transcript</h3>
                <p>Jump from any note to the exact moment it was explained.</p>
                <div className="mini-transcript">
                  <span className="active-time">00:12</span>
                  <p>Subtract 5 from both sides to isolate the x term.</p>
                  <span>00:20</span>
                  <p>Now divide both sides by two.</p>
                  <span>00:28</span>
                  <p>That gives us the final answer.</p>
                </div>
              </article>
              <article className="feature-card detection-feature">
                <span className="feature-icon">
                  <ScanLine size={20} />
                </span>
                <h3>Smart frame detection</h3>
                <p>Captures the frames that matter—not every frame.</p>
                <div className="filmstrip">
                  <div>
                    <span>2x + 5</span>
                    <small>00:12</small>
                  </div>
                  <div className="film-active">
                    <span>2x = 10</span>
                    <small>00:18</small>
                  </div>
                  <div>
                    <span>x = 5</span>
                    <small>00:24</small>
                  </div>
                </div>
              </article>
              <article className="feature-card classify-feature">
                <div>
                  <span className="feature-icon">
                    <Layers3 size={20} />
                  </span>
                  <h3>ML content classification</h3>
                  <p>
                    Understands whether it’s looking at code, a formula, slide, diagram, or
                    question.
                  </p>
                </div>
                <div className="classify-ui">
                  <div className="thumb-code">
                    <code>for (item of list) {"{…}"}</code>
                  </div>
                  <div className="confidence">
                    <span>
                      <b>Code</b>
                      <em>97%</em>
                    </span>
                    <i>
                      <u style={{ width: "97%" }} />
                    </i>
                    <span>
                      <b>Diagram</b>
                      <em>12%</em>
                    </span>
                    <i>
                      <u style={{ width: "12%" }} />
                    </i>
                  </div>
                </div>
              </article>
              <article className="feature-card ocr-feature">
                <span className="feature-icon">
                  <Braces size={20} />
                </span>
                <h3>OCR for equations & code</h3>
                <p>Turns pixels into editable, searchable knowledge.</p>
                <div className="ocr-ui">
                  <div>
                    <small>BEFORE</small>
                    <span className="blur-equation">E = mc²</span>
                  </div>
                  <ArrowRight size={17} />
                  <div>
                    <small>AFTER</small>
                    <code>E = mc²</code>
                  </div>
                </div>
              </article>
              <article className="feature-card notes-feature">
                <span className="feature-icon">
                  <FileText size={20} />
                </span>
                <h3>Structured notes</h3>
                <p>Chapters, concepts, steps, and key points—ready to review.</p>
                <div className="mini-note">
                  <small>KEY POINT</small>
                  <b>Balance both sides</b>
                  <span>Apply every operation equally to preserve the equation.</span>
                </div>
              </article>
            </div>
          </div>
        </section>

        <section className="demo-section section-light" id="demo">
          <div className="container">
            <div className="section-heading centered reveal">
              <div className="eyebrow">Live preview</div>
              <h2>See it in action.</h2>
              <p>One workspace, tuned to the way every subject is taught.</p>
            </div>
            <div className="demo-card">
              <div className="demo-tabs" role="tablist">
                {(Object.keys(demos) as Array<keyof typeof demos>).map((name) => (
                  <button
                    key={name}
                    role="tab"
                    aria-selected={demo === name}
                    className={demo === name ? "active" : ""}
                    onClick={() => setDemo(name)}
                  >
                    {name}
                  </button>
                ))}
              </div>
              <div className="demo-body">
                <div className="demo-frame">
                  <div className="demo-frame-top">
                    <span>{demos[demo].label}</span>
                    <small>{demos[demo].time}</small>
                  </div>
                  <div className="demo-screen">
                    <small>ON SCREEN</small>
                    <code>{demos[demo].visual}</code>
                    <span className="scan-bar" />
                  </div>
                </div>
                <div className="demo-notes">
                  <span className="generated-label">
                    <Sparkles size={14} /> GENERATED NOTE
                  </span>
                  <h3>{demos[demo].result}</h3>
                  <p>{demos[demo].accent}</p>
                  <div className="demo-key">
                    <Check size={16} />
                    <span>
                      <b>Visual verified</b>
                      <small>Matched with transcript at {demos[demo].time}</small>
                    </span>
                  </div>
                  <button className="text-link" onClick={openSignIn}>
                    Open full notes <ArrowRight size={16} />
                  </button>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="stats">
          <div className="container stats-inner">
            <div className="stats-label">
              <span>Sample data</span>
              <p>A glimpse of what NoteSense can capture</p>
            </div>
            <div>
              <strong>10x</strong>
              <span>faster than manual notes</span>
            </div>
            <div>
              <strong>7</strong>
              <span>visual content types</span>
            </div>
            <div>
              <strong>
                <Clock3 size={29} />
              </strong>
              <span>timestamped notes</span>
            </div>
          </div>
        </section>

        <section className="final-cta dark-band">
          <div className="orb orb-four" />
          <div className="container cta-inner reveal">
            <span className="cta-icon">
              <GraduationCap size={26} />
            </span>
            <h2>
              Stop pausing.
              <br />
              Start understanding.
            </h2>
            <p>Turn the next video on your watchlist into notes you’ll actually use.</p>
            <VideoInput dark onGenerate={(url) => window.location.assign("/?workspace=new" + (url ? "&url=" + encodeURIComponent(url) : ""))} />
            <small>Start free. No credit card required.</small>
          </div>
        </section>
      </main>

      <footer id="about">
        <div className="container footer-main">
          <div className="footer-brand">
            <Logo light />
            <p>Watch. Listen. Understand. Note.</p>
          </div>
          <div className="footer-links">
            <div>
              <b>Product</b>
              <a href="#how">How it works</a>
              <a href="#features">Features</a>
              <a href="#demo">Live demo</a>
            </div>
            <div>
              <b>Project</b>
              <a href="#evaluation">Evaluation</a>
              <a href="/?workspace=about">About the team</a>
              <button onClick={() => window.location.assign("/?workspace=about#technology")}>
                Documentation
              </button>
              <button onClick={openSignIn}>Sign in</button>
            </div>
          </div>
        </div>
        <div className="container footer-bottom">
          <span>B.Tech CSE Project · 2025</span>
          <span>Janvi · Jatin Kumar Yadav · Kanak Vijay · Krishna Goel</span>
        </div>
      </footer>
    </div>
  );
}

const go = (route: string) => location.assign(route === "/" ? "/" : "/?workspace=entry");

function AboutPage() {
  const team = [
    ["Janvi", "240491", "Computer Vision", "JK"],
    ["Jatin Kumar Yadav", "240493", "Speech & NLP", "JY"],
    ["Kanak Vijay", "240501", "ML & Multimodal Fusion", "KV"],
    ["Krishna Goel", "240515", "Notes Generation & App", "KG"],
  ];
  return (
    <main className="about-page">
      <section className="about-hero dark-band">
        <div className="orb orb-one" />
        <button className="auth-logo about-logo" onClick={() => go("/")}>
          <span className="logo-mark">
            <Sparkles size={17} />
          </span>
          <span>NoteSense</span>
        </button>
        <div>
          <span className="dark-eyebrow eyebrow">B.Tech CSE Project · 2025</span>
          <h1>
            Built by students,
            <br />
            <span>for students.</span>
          </h1>
          <p>
            We’re building a better bridge between watching a lecture and truly understanding it.
          </p>
          <button className="primary-button" onClick={() => go("/signin")}>
            Try NoteSense <ArrowRight size={17} />
          </button>
        </div>
      </section>
      <section className="about-content">
        <div className="about-overview">
          <span className="eyebrow">Our purpose</span>
          <h2>Lectures are visual. Notes should be too.</h2>
          <p>
            NoteSense combines speech, equations, diagrams, slides, and code into one connected
            learning record—so students can revise what was taught, not only what was said.
          </p>
        </div>
        <div className="about-cards">
          <article>
            <span>
              <AlertTriangle size={21} />
            </span>
            <h3>The problem</h3>
            <p>
              Traditional transcripts lose the equations, diagrams, and code that carry half the
              meaning in technical lectures.
            </p>
          </article>
          <article>
            <span>
              <ScanLine size={21} />
            </span>
            <h3>The research gap</h3>
            <p>
              Most tools understand audio or video in isolation. Our work aligns both into
              timestamped learning events.
            </p>
          </article>
        </div>
        <div className="about-stack" id="technology">
          <h3>Technology stack</h3>
          <div>
            {["Python", "OpenCV", "Whisper", "PyTorch", "Tesseract", "FastAPI", "React"].map(
              (item) => (
                <span key={item}>{item}</span>
              ),
            )}
          </div>
        </div>
        <div className="team-section">
          <div>
            <span className="eyebrow">The team</span>
            <h2>Four disciplines. One shared problem.</h2>
          </div>
          <div className="team-grid">
            {team.map((member) => (
              <article key={member[0]}>
                <div>{member[3]}</div>
                <h3>{member[0]}</h3>
                <span>{member[1]}</span>
                <p>{member[2]}</p>
              </article>
            ))}
          </div>
        </div>
      </section>
      <footer>
        <div className="container footer-bottom">
          <span>NoteSense · Watch. Listen. Understand. Note.</span>
          <button className="text-link" onClick={() => go("/")}>
            Back to landing <ArrowRight size={14} />
          </button>
        </div>
      </footer>
    </main>
  );
}

function EntryPage() {
  return (
    <main className="auth-page">
      <section className="auth-visual">
        <div className="orb auth-orb-one" />
        <div className="orb auth-orb-two" />
        <button className="auth-logo" onClick={() => go("/")}>
          <span className="logo-mark">
            <Sparkles size={17} />
          </span>
          <span>NoteSense</span>
        </button>
        <div className="auth-message">
          <span className="auth-kicker">Watch · Listen · Understand · Note</span>
          <h1>Turn hours of video into minutes of revision.</h1>
          <p>Notes that understand the explanation and everything shown on screen.</p>
        </div>
        <div className="auth-float-card">
          <div>
            <span className="feature-icon">
              <FileText size={18} />
            </span>
            <small>GENERATED NOTES</small>
          </div>
          <h3>Solving linear equations</h3>
          <p>
            <span>00:12</span> Subtract 5 from both sides.
          </p>
          <code>2x + 5 = 15 → 2x = 10</code>
          <div className="auth-success">
            <Check size={13} /> Visual matched with explanation
          </div>
        </div>
      </section>
      <section className="auth-form-side">
        <div className="auth-form">
          <div className="auth-state-icon"><Sparkles size={22} /></div>
          <h2>Welcome to NoteSense</h2>
          <p>Open your local workspace to create notes or continue studying.</p>
          <a className="primary-button full-button" href="/?workspace=home">
            Open workspace <ArrowRight size={17} />
          </a>
        </div>
      </section>
    </main>
  );
}

export default function NoteSenseLanding() {
  const page = new URLSearchParams(location.search).get("workspace");
  if (page === "about") return <AboutPage />;
  if (page === "entry") return <EntryPage />;
  return <LandingPage />;
}
