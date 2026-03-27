# McKinsey Research Methodology — Part 3: Frameworks for Market Entry
**Created:** 2026-03-25 | **Status:** COMPLETE

---

## McKinsey Frameworks for Market Entry Analysis

Market entry is Genesis's most immediate strategic need. These frameworks provide the analytical structure for evaluating whether, when, and how to enter a market.

---

## 1. Market Attractiveness Framework

### Purpose
Determine if a market is worth entering at all, before considering whether Genesis can win.

### Structure
```
Market Attractiveness
├── Market Size & Growth
│   ├── Total Addressable Market (TAM)
│   ├── Serviceable Addressable Market (SAM)
│   ├── Serviceable Obtainable Market (SOM)
│   └── Growth rate (historical + projected)
├── Competitive Dynamics
│   ├── Number and strength of competitors
│   ├── Barriers to entry
│   ├── Substitutes and alternatives
│   └── Buyer power
├── Profitability Potential
│   ├── Industry average margins
│   ├── Pricing power
│   ├── Cost structure (fixed vs. variable)
│   └── Unit economics at scale
└── Market Timing
    ├── Technology readiness
    ├── Customer readiness (awareness, willingness to adopt)
    ├── Regulatory environment
    └── Window of opportunity (how long before it closes?)
```

### Key Questions
- Is this market big enough to matter?
- Is it growing fast enough to create opportunity for new entrants?
- Can a new player achieve attractive margins?
- Is the timing right — not too early (market doesn't exist), not too late (locked up)?

### Application
For any market Genesis evaluates, fill in every node. Gaps are explicit — "we don't know X" is better than ignoring X. Score each branch on a simple scale (strong/neutral/weak) to create a visual heat map.

---

## 2. Right to Win Assessment

### Purpose
Even if a market is attractive, Genesis needs a credible reason to believe it can win. "We're smart" is not a right to win.

### Structure
```
Right to Win
├── Distinctive Capabilities
│   ├── What can Genesis do that others can't?
│   ├── Is this advantage durable or temporary?
│   └── How long until competitors replicate?
├── Strategic Assets
│   ├── Technology (proprietary, open-source leverage)
│   ├── Data (unique access, network effects)
│   ├── Relationships (customer, partner, community)
│   └── Brand/reputation
├── Capability Gaps
│   ├── What's needed that we don't have?
│   ├── Can we build/buy/partner?
│   └── Cost and timeline to close gaps
└── Competitive Position
    ├── Where does Genesis fit vs. incumbents?
    ├── What's the wedge — the initial foothold?
    └── How does the position expand over time?
```

### The Wedge Strategy
McKinsey emphasizes entering through a narrow, defensible wedge rather than competing head-on with incumbents:

1. **Identify an underserved segment** that incumbents neglect or serve poorly
2. **Dominate that segment** with a focused, superior offering
3. **Expand from that base** into adjacent segments using earned credibility and data

For Genesis: The wedge is solo founders / immigrant entrepreneurs who need an AI team, not an AI tool. No incumbent serves this segment with relationship depth.

---

## 3. Porter's Five Forces (Adapted)

### Purpose
Understand the structural forces that determine industry profitability.

| Force | Question | High = Bad for Entrant |
|-------|----------|----------------------|
| **Threat of new entrants** | How easy for others to enter? | Low barriers = more competition |
| **Buyer power** | Can customers easily switch or negotiate? | High switching ease = low lock-in |
| **Supplier power** | Do suppliers (AI model providers) have leverage? | Dependency on one provider = risk |
| **Threat of substitutes** | Can customers solve the problem differently? | Many alternatives = harder sell |
| **Competitive rivalry** | How intense is current competition? | Price wars, feature races = margin pressure |

### AI Market Specifics
- **Supplier power is high** — dependence on foundation model providers (OpenAI, Anthropic, Google). Mitigate through multi-model architecture and local compute.
- **Threat of substitutes is very high** — customers can use ChatGPT, hire a freelancer, use no-code tools, or do it manually. The substitute isn't another AI product; it's the status quo.
- **Barriers to entry are low** — anyone can build on top of APIs. Barriers must be created through data accumulation, relationship depth, and switching costs.

---

## 4. Entry Mode Selection

### Options
| Mode | Description | When to Use | Risk |
|------|-------------|-------------|------|
| **Greenfield** | Build from scratch, own everything | High differentiation needed, unique product | Slowest, highest investment |
| **Platform extension** | Build on existing platforms (API, marketplace) | Fast market access, validation | Platform dependency |
| **Partnership** | Co-build or white-label with established player | Need distribution, credibility | Loss of control |
| **Acquisition** | Buy an existing player | Need speed + existing customer base | Capital intensive, integration risk |

### For Genesis
Greenfield is the right mode because:
1. The product requires deep architectural control (local compute, sovereign data)
2. No existing product can be adapted — the vision is fundamentally different
3. The Founder's philosophy (no VC, bootstrap, own everything) aligns with greenfield
4. Speed to market is less important than product truth — this is a relationship product, not a feature race

---

## 5. Go-to-Market Prioritization Matrix

### Structure
Plot potential customer segments on two axes:
- **X-axis: Ease of acquisition** (can we reach them? do they know they need this?)
- **Y-axis: Value delivered** (how much impact does Genesis have for this segment?)

### Quadrants
```
High Value │ ★ START HERE    │  BUILD TOWARD
           │ (high value,    │  (high value,
           │  easy to reach) │   hard to reach)
           │─────────────────│─────────────────
           │  OPPORTUNISTIC  │  AVOID
Low Value  │ (low value,     │  (low value,
           │  easy to reach) │   hard to reach)
           │─────────────────│─────────────────
           Low Effort ←──────→ High Effort
```

### Prioritization for Genesis
1. **Start here:** Solo technical founders who already use AI tools (know the need, can self-onboard)
2. **Build toward:** Small business owners who don't know AI can help (high value but need education)
3. **Opportunistic:** Developers who want an AI assistant (easy to reach but may not need relationship depth)
4. **Avoid for now:** Enterprise teams (complex sales, long cycles, misaligned with solo founder positioning)

---

## 6. Financial Modeling Framework

### Unit Economics
Every market entry decision requires unit economics at steady state:

```
Revenue per customer per month
- Cost of AI compute per customer per month
- Cost of customer acquisition (amortized over LTV)
- Cost of support per customer per month
= Contribution margin per customer

× Number of customers at Year 1, 2, 3
= Total contribution margin

- Fixed costs (development, infrastructure, operations)
= Operating profit/loss by year

Break-even analysis: When does cumulative contribution > cumulative investment?
```

### Key Metrics to Estimate
| Metric | What It Tells You |
|--------|------------------|
| **CAC (Customer Acquisition Cost)** | How much to get one customer |
| **LTV (Lifetime Value)** | Total revenue from one customer over their lifetime |
| **LTV:CAC ratio** | Must be >3:1 for sustainable growth |
| **Payback period** | Months until CAC is recovered |
| **Churn rate** | Monthly % of customers who leave |
| **ARPU** | Average revenue per user per month |
| **Gross margin** | Revenue minus direct costs (compute, API) |

### The Bootstrap Constraint
Genesis is bootstrapped. No VC runway. This means:
- CAC must be near-zero initially (organic, content, community)
- Revenue must start early (freemium with clear upgrade path)
- Compute costs must be controlled (local-first architecture helps)
- Growth can be slower but must be capital-efficient

---

## 7. Synthesis: The Market Entry Decision

### The Three-Part Test
A market is worth entering if and only if:

1. **The market is attractive** (Framework 1 + Porter's Five Forces)
   - Large enough, growing, with achievable margins
2. **Genesis has a right to win** (Framework 2)
   - Distinctive capability, defensible position, clear wedge
3. **The economics work** (Framework 6)
   - Positive unit economics, achievable within bootstrap constraints

All three must be true. Two out of three is not enough.

### The Output
Every market entry analysis produces a one-page decision document:
- **Recommendation:** Enter / Don't enter / Test first
- **Confidence level:** High / Medium / Low
- **Key assumptions:** What must be true
- **Wedge strategy:** Where to start
- **Timeline:** Key milestones for first 12 months
- **Kill criteria:** What would make us stop

---

## Sources
- Porter, M. E. (1979). How competitive forces shape strategy. *Harvard Business Review*.
- Porter, M. E. (1985). *Competitive Advantage*. Free Press.
- Christensen, C. M. (1997). *The Innovator's Dilemma*. Harvard Business Review Press.
- Moore, G. A. (2014). *Crossing the Chasm*. HarperBusiness.
- Rasiel, E. M. (1999). *The McKinsey Way*. McGraw-Hill.
- Blank, S. (2013). *The Four Steps to the Epiphany*. K&S Ranch.
