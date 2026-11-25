import {
  ArrowDown,
  ArrowRight,
  ArrowUpRight,
  Check,
  CirclePlay,
  Clapperboard,
  Clock3,
  Layers3,
  LockKeyhole,
  Menu,
  Search,
  Sparkles,
  UsersRound,
} from "lucide-react";

const heroFeatures = [
  {
    id: 1,
    icon: Search,
    title: "Find the Signal",
    text: "Bring authorized content sources into one reviewable discovery flow. Keep useful ideas close to the client they belong to.",
  },
  {
    id: 2,
    icon: Sparkles,
    title: "Shape the Story",
    text: "Turn a promising find into a platform-ready draft. Give your team room to refine the caption, voice, and timing.",
  },
  {
    id: 3,
    icon: Clapperboard,
    title: "Publish with Intent",
    text: "Move approved work into a clear publishing queue, with each destination and status visible to the people who need it.",
  },
];

const workflowSteps = ["Discover", "Review", "Create", "Approve", "Schedule"];

export default function Home() {
  return (
    <main>
      <header className="site-header">
        <a className="wordmark" href="#top" aria-label="TikTokUploader home">
          <span className="wordmark-icon"><Layers3 size={18} strokeWidth={2.4} /></span>
          <span>tiktokuploader<span className="wordmark-period">.</span></span>
        </a>
        <nav className="desktop-nav" aria-label="Main navigation">
          <a href="#platform">Platform</a>
          <a href="#workflow">Workflow</a>
          <a href="#pricing">Pricing</a>
          <div class="nav-right">
            <a className="button button-dark" href="#workflow">Try Dashboard</a>
            <a className="button button-light" href="/auth/login">Login</a>
          </div>
        </nav>
        <a className="mobile-menu" href="#workflow" aria-label="Jump to the workflow"><Menu size={21} /></a>
      </header>

      <section className="hero" id="top">
        <div className="hero-copy">
          <div className="announcement"><span className="announcement-dot" /> POWERFUL CONTENT OPERATIONS <ArrowRight size={13} /></div>
          <h1>Good content moves.<br /><span>Great systems</span> keep up.</h1>
          <p className="hero-description">
            Discover ideas, shape content, and coordinate publishing across every client workspace — without losing the thread between them.
          </p>
          <div className="hero-actions">
            <a className="button button-dark" href="#workflow">Explore the Platform</a>
            <a className="button button-light" href="/auth/login">Watch Demo</a>
          </div>
          <div className="hero-footnote"><LockKeyhole size={14} /> Built for teams handling multiple client workflows</div>
        </div>

        <div className="hero-art" aria-label="Illustrative preview of a client content workflow">
          <div className="art-orbit orbit-one" /><div className="art-orbit orbit-two" />
          <div className="art-sticker sticker-top"><span className="sticker-spark"><Sparkles size={14} /></span><span><b>One clear workflow</b><small>From find to publish</small></span></div>
          <div className="app-preview">
            <div className="preview-topbar">
              <div className="preview-brand"><span className="mini-mark"><Layers3 size={12} /></span> Studio</div>
              <div className="preview-search"><Search size={12} /> Search workspace</div>
              <div className="preview-avatar">A</div>
            </div>
            <div className="preview-body">
              <aside className="preview-sidebar">
                <div className="preview-label">WORKSPACE</div>
                <div className="preview-nav selected"><span>▦</span> Overview</div>
                <div className="preview-nav"><span>◈</span> Content library</div>
                <div className="preview-nav"><span>⌕</span> Discovery</div>
                <div className="preview-nav"><span>◷</span> Publishing queue</div>
                <div className="preview-label preview-label-lower">YOUR AGENCY</div>
                <div className="preview-nav"><span>♧</span> Client spaces</div>
              </aside>
              <div className="preview-content">
                <div className="preview-eyebrow">MONDAY, 09:41 AM</div>
                <div className="preview-heading">Your content, in motion<span>Manage the work across your client spaces.</span></div>
                <div className="preview-stats">
                  <div><small>In review</small><b>—</b><span>Ready for a decision</span></div>
                  <div><small>Scheduled</small><b>—</b><span>Upcoming publishing</span></div>
                  <div><small>Client spaces</small><b>—</b><span>All in one view</span></div>
                </div>
                <div className="preview-board">
                  <div className="board-head"><b>Content workflow</b><span>Illustrative preview</span></div>
                  <div className="board-row">
                    <span className="board-icon icon-lilac"><Search size={14} /></span>
                    <span className="board-title"><b>Discovery inbox</b><small>Review new ideas</small></span>
                    <span className="board-state">Discover</span>
                    <ArrowRight size={14} className="board-arrow" />
                  </div>
                  <div className="board-row">
                    <span className="board-icon icon-peach"><Sparkles size={14} /></span>
                    <span className="board-title"><b>Draft studio</b><small>Prepare a post for review</small></span>
                    <span className="board-state">Create</span>
                    <ArrowRight size={14} className="board-arrow" />
                  </div>
                  <div className="board-row">
                    <span className="board-icon icon-mint"><Clock3 size={14} /></span>
                    <span className="board-title"><b>Publishing queue</b><small>Plan approved content</small></span>
                    <span className="board-state">Schedule</span>
                    <ArrowRight size={14} className="board-arrow" />
                  </div>
                </div>
              </div>
            </div>
          </div>
          <div className="art-sticker sticker-bottom"><span className="sticker-check"><Check size={14} /></span><span><b>Every client, in context</b><small>Work stays organized</small></span></div>
          <div className="preview-caption"><span className="caption-line" /> A calmer way to run the content pipeline</div>
        </div>

        <a href="#platform" className="scroll-cue"><ArrowDown size={14} /> SCROLL TO EXPLORE</a>
      </section>

      <section className="platform-section" id="platform">
        <div className="section-intro">
          <div className="section-kicker">THE PLATFORM FOR AGENCIES</div>
          <h2>From scattered tasks<br />to a <span>steady rhythm.</span></h2>
          <p>
            Content work crosses tools, people, and platforms. Keep the process visible from the first idea to the final approval.
          </p>
        </div>
        <div className="feature-grid">
          {heroFeatures.map(({ id, icon: Icon, title, text }) => (
            <article className="feature-card" key={id}>
              <div className="feature-top">
                <span className="feature-icon"><Icon size={19} /></span>
                <span className="feature-number">{id}</span>
              </div>
              <h3>{title}</h3>
              <p>{text}</p>
              <a href="#workflow" aria-label={`Explore ${title}`}><ArrowUpRight size={17} /></a>
            </article>
          ))}
        </div>
      </section>

      <section className="workflow-section" id="workflow">
        <div className="workflow-copy">
          <div className="section-kicker">A WORKFLOW YOUR TEAM CAN FOLLOW</div>
          <h2>Less chasing.<br /><span>More creating.</span></h2>
          <p>
            Give every idea a next step. Keep approvals easy to find, responsibilities clear, and each client's work in its own space.
          </p>
          <a className="text-link" href="#top">Back to the top <ArrowUpRight size={15} /></a>
        </div>
        <div className="workflow-panel">
          <div className="workflow-panel-head">
            <div>
              <span className="panel-overline">THE CONTENT LOOP</span>
              <h3>A clear next step, every time.</h3>
            </div>
            <span className="loop-mark"><Layers3 size={17} /></span>
          </div>
          <div className="workflow-steps">
            {workflowSteps.map((step, index) => (
              <div className="workflow-step" key={step}>
                <span className={`step-index ${index === 4 ? "step-last" : ""}`}>
                  {index === 4 ? <Check size={14} /> : `0${index + 1}`}
                </span>
                <span className="step-name">{step}</span>
                {index < workflowSteps.length - 1 && <span className="step-connector" />}
              </div>
            ))}
          </div>
          <div className="workflow-note">
            <span className="note-icon"><Check size={14} /></span>
            <span>
              <b>People stay in control.</b>
              <small>Review and approval remain part of the process.</small>
            </span>
          </div>
        </div>
      </section>

      <section className="closing-cta">
        <div className="section-kicker">YOUR CONTENT, WITH A LITTLE MORE CLARITY</div>
        <h2>Make room for the work<br />that <span>moves people.</span></h2>
        <p>
          Bring your client content workflow into focus. Agencies discover, approve, and schedule content across every client workspace — without losing the thread between them.
        </p>
        <div className="button-group">
          <a className="button button-white" href="/auth/login">Get Started Today</a>
          <a className="button button-dark" href="#workflow">See How It Works</a>
        </div>
      </section>

      <footer className="site-footer">
        <a className="wordmark footer-wordmark" href="#top">
          <span className="wordmark-icon"><Layers3 size={26} strokeWidth={2.4} /></span>
          <span>tiktokuploader<span className="wordmark-period">.</span></span>
        </a>
        <span className="footer-copy">Content operations for teams that do it all.</span>
        <a className="footer-top" href="#top">Back to top ↑</a>
        <span className="footer-year">© 2026 TikTokUploader</span>
      </footer>
    </main>
  );
}