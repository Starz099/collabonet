import { useEffect, useRef, useState } from "react";
import camera from "../assets/landing/camera.webp";
import "./Landing.css";

export default function Landing() {
  const [open, setOpen] = useState(false);
  const toggle = useRef(null);

  useEffect(() => {
    if (!open) return;
    function close(event) {
      if (!toggle.current?.contains(event.target)) setOpen(false);
    }
    function escape(event) {
      if (event.key === "Escape") {
        setOpen(false);
        toggle.current?.focus();
      }
    }
    document.addEventListener("click", close);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("click", close);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  return (
    <div id="home" className="landing">
      <title>CollaboNet — Find your next collab</title>
      <svg className="symbols" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">
        <defs>
          <filter id="ink"><feTurbulence type="fractalNoise" baseFrequency=".11" numOctaves="3" result="noise"/><feDisplacementMap in="SourceGraphic" in2="noise" scale="3"/></filter>
          <symbol id="arrow" viewBox="0 0 48 20">
            <path d="M1 10h45m-10-9 10 9-10 9" fill="none" stroke="currentColor" strokeWidth="1.8"/>
          </symbol>
          <symbol id="spark" viewBox="0 0 100 100">
            <path d="M42 1h16v31l27-16 8 14-27 16 31 10-5 16-30-11 8 32-16 4-7-30-17 27-14-9 17-26-31 3-1-16 32-2L9 24l11-12 22 21Z" fill="currentColor"/>
          </symbol>
          <symbol id="star" viewBox="0 0 102 104">
            <path d="M45 39 70 4 62 43 98 58 59 62 47 98 40 65 4 73 33 49 17 21 48 41Z" strokeWidth="5" strokeLinejoin="round" fill="none" stroke="currentColor"/>
          </symbol>
        </defs>
      </svg>
      <header>
        <a className="logo" href="#home">collabonet<svg aria-hidden="true"><use href="#spark"/></svg></a>
        <button
          ref={toggle}
          type="button"
          aria-label="Toggle navigation"
          aria-expanded={open}
          aria-controls="menu"
          onClick={() => setOpen(!open)}
        />
        <nav id="menu" className={open ? "open" : ""} aria-label="Main">
          <a href="#home">Home</a>
          <a href="#creators">For creators</a>
          <a href="#brands">For brands</a>
          <a href="#how">How it works</a>
        </nav>
        <a className="login" href="/start">Sign in <span>↗</span></a>
      </header>
      <main>
        <section className="cover" aria-labelledby="title">
          <img className="sky" src={camera} fetchPriority="high" alt="Photographer in a pink bucket hat holding a film camera under a blue sky" />
          <div className="headline">
            <h1 id="title"><span>Find your</span> <span>next</span> <span>collab</span></h1>
            <svg className="circle" viewBox="0 0 440 190" aria-hidden="true">
              <g filter="url(#ink)" stroke="currentColor" fill="none">
                <path strokeWidth="10" d="M356 22C252-6 50 24 13 100S156 193 307 157C439 126 483 47 352 24S51 52 28 117C9 173 197 215 367 148"/>
                <path strokeWidth="3" d="M142 179C-6 181-11 104 40 65 117 7 403-18 425 63S197 205 68 169"/>
              </g>
            </svg>
            <div className="note"><span>For brands</span><span>&amp; creators</span></div>
            <svg className="swirl sketch" aria-hidden="true" viewBox="0 0 154 125">
              <path d="M142 4c-32 86-99 74-78 36 26-44 79 50-52 64m23-26L8 105l38 12"/>
            </svg>
          </div>
          <div className="intro">
            <p>Meet your creative match, sign the brief, and manage payments in one place.</p>
            <a className="action" href="/start">Get started <svg aria-hidden="true"><use href="#arrow"/></svg></a>
          </div>
          <svg className="burst" aria-hidden="true" viewBox="0 0 150 134">
            <use href="#star" width="106" height="106" x="2" y="2"/>
            <use href="#star" width="53" height="53" x="91" y="74"/>
          </svg>
          <svg className="rays sketch" viewBox="0 0 110 94" aria-hidden="true"><path d="M5 53 40 7M25 66 95 29M35 84l61-2"/></svg>
          <div className="snapshot" aria-hidden="true">
            <div className="photo skate"></div>
            <svg viewBox="0 0 100 88" className="heart sketch"><path d="M45 79C-44 9 34-19 46 32 69-26 134 15 45 81Z"/></svg>
          </div>
        </section>
        <section id="how">
          <div className="steps-title">
            <h2><em>How it</em> works</h2>
            <div className="photo jump" role="img" aria-label="Dancer leaping in midair"></div>
          </div>
          <div className="steps">
            <details name="step" open>
              <summary>Find a match</summary>
              <p>Brands can invite creators directly. Creators can browse open briefs and apply to the ones that fit their style.</p>
            </details>
            <details name="step">
              <summary>Agree on the brief</summary>
              <p>Once both sides say yes, use the shared chat to settle the fee, deadlines and deliverables. Turn those details into a contract and sign it together.</p>
            </details>
            <details name="step">
              <summary>Fund the project</summary>
              <p>The brand puts the agreed fee on hold. Creators can check that the project is funded before starting work.</p>
            </details>
            <details name="step">
              <summary>Deliver and get paid</summary>
              <p>Submit the work for review. The brand can request changes or approve the delivery to release payment.</p>
            </details>
          </div>
        </section>
        <div className="paths">
          <section id="creators">
            <div className="photo sound" role="img" aria-label="DJ listening through silver headphones"></div>
            <div>
              <h2><em>For</em> creators</h2>
              <p>Show your portfolio and find paid briefs that suit your audience.</p>
              <a className="action" href="/start?next=/creator/find-work">Find paid work <svg aria-hidden="true"><use href="#arrow"/></svg></a>
            </div>
          </section>
          <section id="brands">
            <div className="photo style" role="img" aria-label="Fashion creator in lime sunglasses"></div>
            <div>
              <h2><em>For</em> brands</h2>
              <p>Browse portfolios and invite creators to your next campaign.</p>
              <a className="action" href="/start?next=/brand/discover">Find creators <svg aria-hidden="true"><use href="#arrow"/></svg></a>
            </div>
          </section>
        </div>
      </main>
      <footer>
        <a className="logo" href="#home">collabonet<svg aria-hidden="true"><use href="#spark"/></svg></a>
        <a href="#home">Back to top ↑</a>
      </footer>
    </div>
  );
}
