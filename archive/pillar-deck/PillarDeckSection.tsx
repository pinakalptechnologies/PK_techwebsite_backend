/**
 * Archived 4-tile stacking pillar deck animation UI (extracted from PK_frontend/src/pages/ServicesPage.tsx).
 *
 * Host imports needed when re-mounting inside PK_frontend:
 *   import { domains, executivePillars, pillarPathForSlug, type ViewMode } from "@/content/site"
 *   import "./pillar-deck.css"
 */

import { useEffect, useRef, useState } from "react"
import { ArrowRight, ArrowUpRight } from "lucide-react"
import { Link } from "react-router-dom"

import { domains, executivePillars, pillarPathForSlug, type ViewMode } from "@/content/site"

export const PILLAR_ARCHITECTURE: Record<
  string,
  {
    surface: string
    sla: string
    modules: ReadonlyArray<{ layer: string; title: string; spec: string }>
  }
> = {
  "enterprise-core": {
    surface: "Multi-tenant Web Portals · PostgreSQL · ERP APIs",
    sla: "Row-locked ACID ledgers",
    modules: [
      { layer: "01 / CORE", title: "ERP, CRM & WMS Engines", spec: "Orders, bins, bills, approvals" },
      { layer: "02 / LEDGER", title: "GST / Payment Reconciliation", spec: "Audit trails & automated settlement" },
      { layer: "03 / ACCESS", title: "Fine-Grained RBAC Matrix", spec: "Branch isolation & session control" },
      { layer: "04 / PORTAL", title: "Vendor & Client Workspaces", spec: "Live dispatch, quotes & B2B checkout" },
    ],
  },
  "applied-ai-vision": {
    surface: "Private RAG · MCP Tooling · RTSP/WebRTC CV",
    sla: "Sub-200ms vector + stream inference",
    modules: [
      { layer: "01 / RETRIEVAL", title: "Hybrid Vector + BM25 RAG", spec: "Permission-scoped citations on internal docs" },
      { layer: "02 / AGENTS", title: "MCP & Voice Orchestrators", spec: "Safe read/write connectors to ERP/CRM" },
      { layer: "03 / VISION", title: "Cloud VMS, PPE & ANPR", spec: "Browser stream overlays & gate triggers" },
      { layer: "04 / GUARD", title: "Deterministic Evals & Gates", spec: "Human approval checkpoints & drift logs" },
    ],
  },
  "data-scrapers-automation": {
    surface: "Headless Fleets · S3/ClickHouse · REST/gRPC",
    sla: "Idempotent CDC replay",
    modules: [
      { layer: "01 / EXTRACT", title: "Browser & DOM Extraction Grid", spec: "Anti-bot sessions & residential proxies" },
      { layer: "02 / PIPELINE", title: "CDC & Streaming ETL/ELT", spec: "Schema validation & deduped lakehouse writes" },
      { layer: "03 / SYNC", title: "Bidirectional Webhook Bus", spec: "Dead-letter queues & idempotency keys" },
      { layer: "04 / BI", title: "Executive Telemetry Views", spec: "Live catalog, supply & SLA scorecards" },
    ],
  },
  "security-cloud-web3": {
    surface: "WAF · Zero-Trust IAM · Kubernetes · SSR/Web3",
    sla: "99.99% multi-zone edge posture",
    modules: [
      { layer: "01 / PERIMETER", title: "WAF, DDoS & Bot Scrubbing", spec: "Edge rate-limits & anomaly signatures" },
      { layer: "02 / AI DEFENSE", title: "Prompt Firewall & Red-Teaming", spec: "Blocks jailbreaks & PII exfiltration" },
      { layer: "03 / INFRA", title: "Terraform IaC & K8s Mesh", spec: "WireGuard/Tailscale + zero-downtime CI/CD" },
      { layer: "04 / GROWTH", title: "SSR/GEO & Audit Ledgers", spec: "Static speed & verifiable on-chain proofs" },
    ],
  },
}

type DeckPhase = "deck" | "exiting" | "matrix"

function trackSpecular(event: React.PointerEvent<HTMLElement>) {
  const rect = event.currentTarget.getBoundingClientRect()
  event.currentTarget.style.setProperty("--mx", `${event.clientX - rect.left}px`)
  event.currentTarget.style.setProperty("--my", `${event.clientY - rect.top}px`)
}

export function PillarDeckSection({
  viewMode,
  onPhaseChange,
}: {
  viewMode: ViewMode
  onPhaseChange?: (phase: DeckPhase) => void
}) {
  const [deckPhase, setDeckPhase] = useState<DeckPhase>("deck")
  const deckStageRef = useRef<HTMLElement>(null)
  const deckCardsRef = useRef<HTMLDivElement>(null)
  const phaseRef = useRef<DeckPhase>("deck")
  const phaseTimerRef = useRef<number | null>(null)
  const lockUntilRef = useRef(0)

  useEffect(() => {
    onPhaseChange?.(deckPhase)
  }, [deckPhase, onPhaseChange])

  // Pinned 4-Pillar Deck -> Calm Two-Beat Transition (220ms fade-out + 830ms matrix)
  useEffect(() => {
    if (typeof window === "undefined") return
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches
    const compact = window.matchMedia("(max-width: 1023px), (max-height: 679px)").matches
    if (reduced || compact) {
      setDeckPhase("matrix")
      phaseRef.current = "matrix"
      return
    }

    let raf = 0
    let lastNow = performance.now()
    const curRise = [0, 0, 0]
    const tgtRise = [0, 0, 0]
    let deckCards: HTMLElement[] = deckCardsRef.current
      ? Array.from(deckCardsRef.current.querySelectorAll<HTMLElement>(".deck-card"))
      : []

    const clamp01 = (v: number) => Math.max(0, Math.min(1, v))

    const clearPhaseTimer = () => {
      if (phaseTimerRef.current !== null) {
        window.clearTimeout(phaseTimerRef.current)
        phaseTimerRef.current = null
      }
    }

    const update = () => {
      raf = 0
      const now = performance.now()
      const dt = Math.min(0.05, Math.max(0.004, (now - lastNow) / 1000))
      lastNow = now
      const alpha = 1 - Math.exp(-12 * dt)
      const viewH = window.innerHeight || 900
      let needsMoreFrames = false

      const stage = deckStageRef.current
      const cardsWrap = deckCardsRef.current
      if (stage && cardsWrap) {
        const sRect = stage.getBoundingClientRect()
        const runway = Math.max(1, sRect.height - viewH)
        const s = clamp01(-sRect.top / runway)

        // Slide-up is 1.5x longer. The wait before the next slide starts stays 96px.
        const dwell = 96 / 688
        const slide = 48 / 688
        const raws = [1, 2, 3].map((n) => clamp01((s - (n * dwell + (n - 1) * slide)) / slide))

        for (let i = 0; i < 3; i++) {
          tgtRise[i] = raws[i]
          const diff = tgtRise[i] - curRise[i]
          if (Math.abs(diff) < 0.002) {
            curRise[i] = tgtRise[i]
          } else {
            curRise[i] += diff * alpha
            needsMoreFrames = true
          }
        }

        const [rise2, rise3, rise4] = curRise
        if (deckCards.length === 0) {
          deckCards = Array.from(cardsWrap.querySelectorAll<HTMLElement>(".deck-card"))
        }

        const specs = [
          {
            rise: 1,
            y: 0,
            scale: 1 - rise2 * 0.055 - rise3 * 0.035 - rise4 * 0.025,
            blur: rise2 * 4.5 + rise3 * 2.0 + rise4 * 1.0,
            op: 1 - rise2 * 0.38 - rise3 * 0.34,
          },
          {
            rise: rise2,
            y: (1 - rise2) * 108,
            scale: 1 - rise3 * 0.055 - rise4 * 0.035,
            blur: rise3 * 4.5 + rise4 * 2.0,
            op: rise2 < 0.01 ? 1 : 1 - rise3 * 0.38 - rise4 * 0.34,
          },
          {
            rise: rise3,
            y: (1 - rise3) * 108,
            scale: 1 - rise4 * 0.055,
            blur: rise4 * 4.5,
            op: 1 - rise4 * 0.38,
          },
          {
            rise: rise4,
            y: (1 - rise4) * 108,
            scale: 1,
            blur: 0,
            op: 1,
          },
        ]

        deckCards.forEach((card, idx) => {
          const sp = specs[idx]
          if (!sp) return
          const hidden = idx > 0 && sp.rise <= 0.002
          card.style.setProperty("--card-y", `${sp.y.toFixed(2)}%`)
          card.style.setProperty("--card-scale", sp.scale.toFixed(4))
          card.style.setProperty("--card-blur", `${sp.blur.toFixed(2)}px`)
          card.style.setProperty("--card-opacity", Math.max(0.22, sp.op).toFixed(3))
          card.style.setProperty("--card-vis", hidden ? "hidden" : "visible")
          card.style.pointerEvents = hidden ? "none" : "auto"
        })

        // Two-beat reversible transition (~220ms fade -> ~830ms matrix), only AFTER Pillar 04 finishes rising & dwells
        if (phaseRef.current === "deck" && s >= 0.814 && (rise4 >= 0.995 || s >= 0.96)) {
          phaseRef.current = "exiting"
          setDeckPhase("exiting")
          if (s < 0.96) {
            lockUntilRef.current = performance.now() + 1050
          }
          clearPhaseTimer()
          phaseTimerRef.current = window.setTimeout(() => {
            phaseTimerRef.current = null
            if (phaseRef.current === "exiting") {
              phaseRef.current = "matrix"
              setDeckPhase("matrix")
            }
          }, 220)
        } else if (phaseRef.current !== "deck" && s < 0.72) {
          clearPhaseTimer()
          lockUntilRef.current = 0
          phaseRef.current = "deck"
          setDeckPhase("deck")
        }
      }

      if (needsMoreFrames) {
        raf = requestAnimationFrame(update)
      }
    }

    const kick = () => {
      if (!raf) raf = requestAnimationFrame(update)
    }

    const onResize = () => {
      if (deckCardsRef.current) {
        deckCards = Array.from(deckCardsRef.current.querySelectorAll<HTMLElement>(".deck-card"))
      }
      kick()
    }

    const onWheelGuard = (event: WheelEvent) => {
      if (performance.now() < lockUntilRef.current) {
        event.preventDefault()
      }
    }

    update()
    window.addEventListener("scroll", kick, { passive: true })
    window.addEventListener("resize", onResize, { passive: true })
    window.addEventListener("wheel", onWheelGuard, { passive: false })
    return () => {
      if (raf) cancelAnimationFrame(raf)
      clearPhaseTimer()
      window.removeEventListener("scroll", kick)
      window.removeEventListener("resize", onResize)
      window.removeEventListener("wheel", onWheelGuard)
    }
  }, [])

  return (
    <section
      ref={deckStageRef}
      className={`pillars-deck-stage is-${deckPhase}`}
      aria-label="Stacked engineering pillars"
    >
      <div className="pillars-deck-sticky">
        <div className="deck-viewport">
          <div className="deck-cards" ref={deckCardsRef} aria-hidden={deckPhase === "matrix"}>
            {executivePillars.map((pillar, index) => {
              const summary = viewMode === "executive" ? pillar.executiveSummary : pillar.technicalSummary
              const pillarDomains = domains.filter((d) => d.pillarSlug === pillar.slug)
              const arch = PILLAR_ARCHITECTURE[pillar.slug]

              return (
                <article key={pillar.slug} className="deck-card" style={{ zIndex: index + 1 }}>
                  <div className="pillar-card-top">
                    <div className="pillar-card-top-left">
                      <span className="pillar-floor-pill mono-tag">
                        PILLAR {pillar.number} · {pillar.domainCount} SECTORS · {pillar.serviceCount} SERVICES
                      </span>
                    </div>
                    <div className="pillar-ticks" aria-label={`Pillar ${pillar.number} of 04`}>
                      <span className="mono-tag pillar-tick-num">{pillar.number}</span>
                      <span className="pillar-tick-bars" aria-hidden="true">
                        {[0, 1, 2, 3].map((tickIdx) => (
                          <i key={tickIdx} className={tickIdx === index ? "is-active" : ""} />
                        ))}
                      </span>
                    </div>
                  </div>

                  <div className="pillar-card-grid">
                    <div className="pillar-card-left">
                      <div className="pillar-card-intro">
                        <h2 className="pillar-card-title">
                          <span className="pillar-title-arrow" aria-hidden="true">
                            <ArrowRight size={28} strokeWidth={1.75} />
                          </span>
                          <span>{pillar.title}</span>
                        </h2>
                        <p className="pillar-card-summary">{summary}</p>
                      </div>

                      <ul className={`pillar-domain-links pillar-domains-count-${pillarDomains.length}`}>
                        {pillarDomains.map((dom) => (
                          <li key={dom.id}>
                            <Link
                              to={`${pillarPathForSlug(dom.pillarSlug)}#${dom.id}`}
                              className="pillar-domain-card-btn"
                            >
                              <span className="pillar-dom-name">{dom.name}</span>
                              <span className="pillar-dom-meta mono-tag">
                                {dom.services.length} services →
                              </span>
                            </Link>
                          </li>
                        ))}
                      </ul>

                      <div className="pillar-card-actions">
                        <Link
                          className="explore pillar-explore pillar-explore-btn"
                          to={pillarPathForSlug(pillar.slug)}
                        >
                          Explore capabilities
                          <span className="explore-icon" aria-hidden="true">
                            <ArrowUpRight />
                          </span>
                        </Link>
                        <Link
                          className="service-request pillar-scope-btn"
                          to={`/request?service=${encodeURIComponent(pillar.title)}`}
                        >
                          Scope this pillar
                        </Link>
                      </div>
                    </div>

                    <div
                      className="pillar-preview obsidian-surface specular-card"
                      onPointerMove={trackSpecular}
                    >
                      <div className="pillar-preview-head">
                        <span className="mono-tag">SYSTEM ARCHITECTURE · {pillar.number}</span>
                        <span className="mono-tag pillar-preview-sla">{arch.sla}</span>
                      </div>
                      <div className="pillar-preview-modules">
                        {arch.modules.map((mod) => (
                          <div key={mod.layer} className="pillar-module-row">
                            <span className="mono-tag pillar-module-layer">{mod.layer}</span>
                            <div>
                              <strong>{mod.title}</strong>
                              <p>{mod.spec}</p>
                            </div>
                          </div>
                        ))}
                      </div>
                      <div className="pillar-preview-foot mono-tag">
                        <span>{arch.surface}</span>
                        <span>
                          {pillar.domainCount} domains · {pillar.serviceCount} services
                        </span>
                      </div>
                    </div>
                  </div>
                </article>
              )
            })}
          </div>
        </div>
      </div>
    </section>
  )
}
