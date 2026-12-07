import { useEffect, useState, type ReactNode } from "react";
import { useAuth } from "../auth";
import {
  BellIcon,
  ChartIcon,
  ChatIcon,
  ClipboardIcon,
  FileIcon,
  ListIcon,
  SearchIcon,
  ShieldIcon,
  TruckIcon,
  UserIcon,
} from "../components/Icons";
import { Link } from "../router";

const SECTIONS = [
  { id: "about", label: "About" },
  { id: "services", label: "Services" },
  { id: "how", label: "How it works" },
  { id: "contact", label: "Contact" },
];

const SERVICES = [
  { icon: <UserIcon />, title: "Driver files", text: "CDL, medical card and hire details for every driver, in one list." },
  { icon: <TruckIcon />, title: "Truck binder", text: "Registration, annual inspection and insurance for each unit." },
  { icon: <BellIcon />, title: "Expiry alerts", text: "See what expires in the next 30 days before it becomes a fine." },
  { icon: <FileIcon />, title: "Document vault", text: "Upload PDFs and photos and find them again in seconds." },
  { icon: <ClipboardIcon />, title: "Inspections", text: "Know which trucks are due for their annual inspection." },
  { icon: <ListIcon />, title: "Activity log", text: "Every change is recorded with who made it and when." },
  { icon: <SearchIcon />, title: "FMCSA data", text: "Pull your inspections and violations by DOT number.", soon: true },
  { icon: <ChatIcon />, title: "AI assistant", text: "Ask questions about your fleet in plain English.", soon: true },
];

export default function Landing() {
  const { me } = useAuth();
  const [scrolled, setScrolled] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 40);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <div className="landing">
      <header className={`site-header ${scrolled ? "scrolled" : ""}`}>
        <div className="container header-inner">
          <a href="#top" className="brand brand-light">
            <ShieldIcon size={26} />
            <span>
              Fleet<b>Shield</b>
            </span>
          </a>
          <button
            className="menu-toggle"
            aria-label="Menu"
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen(!menuOpen)}
          >
            <span />
          </button>
          <nav className={`site-nav ${menuOpen ? "open" : ""}`} onClick={() => setMenuOpen(false)}>
            {SECTIONS.map((s) => (
              <a key={s.id} href={`#${s.id}`}>
                {s.label}
              </a>
            ))}
            {me ? (
              <Link to="/app" className="btn btn-primary btn-small">
                Open dashboard
              </Link>
            ) : (
              <>
                <Link to="/login">Sign in</Link>
                <Link to="/register" className="btn btn-primary btn-small">
                  Start free
                </Link>
              </>
            )}
          </nav>
        </div>
      </header>

      <section className="hero" id="top">
        <div className="container hero-inner">
          <p className="eyebrow">Safety &amp; DOT compliance for carriers</p>
          <h1>Compliance, made simple.</h1>
          <p className="hero-text">
            Track your drivers, trucks and paperwork in one clear place. FleetShield tells you what expires next, so you
            never get caught off guard.
          </p>
          <div className="hero-actions">
            <Link to="/register" className="btn btn-primary btn-large btn-arrow">
              Get started
            </Link>
            <a href="#services" className="btn btn-outline-light btn-large">
              See features
            </a>
          </div>
        </div>
      </section>

      <section className="section" id="about">
        <div className="container">
          <SectionTitle title="About us" text="Built for small and mid-size carriers who don't have a full safety department." />
          <div className="about">
            <AppPreview />
            <div className="about-text">
              <h3>Welcome to FleetShield</h3>
              <p>
                Missing a medical card or an expired registration can stop a truck and cost thousands in fines.
                Spreadsheets and folders make it easy to miss one date.
              </p>
              <p>
                FleetShield keeps every date and document in one place and shows you a simple list of what needs
                attention. No training needed: if you can use email, you can use FleetShield.
              </p>
              <Link to="/register" className="btn btn-primary btn-arrow">
                Create free account
              </Link>
            </div>
          </div>

          <div className="cards">
            <InfoCard icon={<ShieldIcon />} title="Our mission">
              Keep every truck on the road and every driver qualified, without the paperwork stress.
            </InfoCard>
            <InfoCard icon={<ChartIcon />} title="Our approach">
              Simple screens, clear colors: green is fine, orange is due soon, red needs action now.
            </InfoCard>
            <InfoCard icon={<ListIcon />} title="Our promise">
              Your data stays yours. Every change is logged so you are ready for any audit.
            </InfoCard>
          </div>
        </div>
      </section>

      <section className="section section-alt" id="services">
        <div className="container">
          <SectionTitle title="Services" text="Everything a safety manager needs, without the clutter." />
          <div className="services">
            {SERVICES.map((s) => (
              <div key={s.title} className="service">
                <span className="service-icon">{s.icon}</span>
                <h4>
                  {s.title}
                  {s.soon && <span className="soon">Soon</span>}
                </h4>
                <p>{s.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="cta">
        <div className="container cta-inner">
          <h2>Stop chasing paperwork</h2>
          <p>Add your fleet today and see what needs attention in minutes.</p>
          <Link to="/register" className="btn btn-outline-light btn-large">
            Start for free
          </Link>
        </div>
      </section>

      <section className="section" id="how">
        <div className="container">
          <SectionTitle title="How it works" text="Three steps. Most fleets are set up in one afternoon." />
          <div className="steps">
            <Step n={1} title="Add your fleet">
              Enter your drivers and trucks with their expiry dates.
            </Step>
            <Step n={2} title="Upload documents">
              Attach CDLs, medical cards, registrations and permits.
            </Step>
            <Step n={3} title="Stay ahead">
              Check your dashboard: everything due in the next 30 days is listed first.
            </Step>
          </div>
        </div>
      </section>

      <footer className="site-footer" id="contact">
        <div className="container footer-inner">
          <div>
            <a href="#top" className="brand brand-light">
              <ShieldIcon size={24} />
              <span>
                Fleet<b>Shield</b>
              </span>
            </a>
            <p>Safety and DOT compliance, made simple.</p>
          </div>
          <div>
            <h5>Product</h5>
            <a href="#services">Features</a>
            <a href="#how">How it works</a>
            <Link to="/register">Create account</Link>
          </div>
          <div>
            <h5>Contact</h5>
            <a href="mailto:hello@example.com">hello@example.com</a>
          </div>
        </div>
        <div className="container footer-bottom">© {new Date().getFullYear()} FleetShield. All rights reserved.</div>
      </footer>
    </div>
  );
}

function SectionTitle({ title, text }: { title: string; text: string }) {
  return (
    <div className="section-title">
      <h2>{title}</h2>
      <span className="divider" />
      <p>{text}</p>
    </div>
  );
}

function InfoCard({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <div className="info-card">
      <span className="info-icon">{icon}</span>
      <h4>{title}</h4>
      <p>{children}</p>
    </div>
  );
}

function Step({ n, title, children }: { n: number; title: string; children: ReactNode }) {
  return (
    <div className="step">
      <span className="step-n">{n}</span>
      <h4>{title}</h4>
      <p>{children}</p>
    </div>
  );
}

/** A small picture of the dashboard, drawn with HTML/CSS (no image files). */
function AppPreview() {
  return (
    <div className="preview" aria-hidden="true">
      <div className="preview-bar">
        <i />
        <i />
        <i />
      </div>
      <div className="preview-body">
        <div className="preview-stats">
          <span>
            <b>24</b>Drivers
          </span>
          <span>
            <b>18</b>Trucks
          </span>
          <span className="danger">
            <b>2</b>Expired
          </span>
        </div>
        <div className="preview-row danger">
          <b>M. Johnson</b> Medical card expired 3 days ago
        </div>
        <div className="preview-row warn">
          <b>Truck #214</b> Registration expires in 9 days
        </div>
        <div className="preview-row warn">
          <b>D. Smith</b> CDL expires in 21 days
        </div>
        <div className="preview-row ok">
          <b>Truck #108</b> Inspection passed
        </div>
      </div>
    </div>
  );
}
