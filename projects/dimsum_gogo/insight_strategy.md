# Dimsum GoGo — INSIGHT Strategy

**Date:** 2026-03-26
**Phase:** INSIGHT (Understanding → Strategy → Pilot Plan)
**Client:** Jackson, Restaurant Manager @ Dim Sum Go Go (Michelin Bib Gourmand, Chinatown NYC)

---

## 1. Industry Research Integration (CC1)

### Restaurant AI Market Landscape

| Player | Price Range | Core Offering | Weakness |
|--------|-----------|---------------|----------|
| **MARA AI** | $49-599/mo | AI review response, multi-platform | Review-only, no operational AI, no catering/pricing |
| **Birdeye** | $299-499/mo | Reputation management, review monitoring, listings | Enterprise-focused, complex setup, overkill for single-location |
| **SOCi** | $299-499/mo | Multi-location reputation + social | Built for chains (100+ locations), not independent restaurants |
| **Bloom Intelligence** | $99-299/mo | Guest engagement, WiFi marketing | Narrow focus on in-restaurant data capture, no review/email AI |
| **Reviewly.ai** | $39.99/mo | Google Reviews auto-reply | Template-based, single channel, no voice matching, no business logic |
| **Owner.com** | $199-399/mo | Restaurant website + ordering | Website/ordering focus, not operational AI |
| **Generic ChatGPT** | $20/mo | General AI chat | No business memory, no channel integration, hallucination risk on menus/prices |

**Market price range:** $5-599/month. Sweet spot for independent restaurants: $99-299/month.

### Key Market Insight

Every competitor solves **one slice** of restaurant communications:
- Review tools handle reviews only
- Email tools handle email only
- Social tools handle social only

**Nobody offers a unified AI that knows the business end-to-end** — menus, pricing rules, catering packages, voice, AND handles all channels from one brain.

### Technical Requirements

- **Google Business Profile API** — required for review monitoring and response posting. OAuth 2.0, business verification needed. Jackson must grant access to Dim Sum Go Go's Google listing.
- **Yelp Fusion API** — read-only (reviews). Response posting requires Yelp for Business account access (no public API for posting replies — manual or browser automation).
- **Gmail API** — for email drafts. OAuth 2.0, Jackson authorizes.
- **Instagram Graph API** — for DM and comment response. Requires Facebook Business connection.

---

## 2. Genesis Competitive Positioning

### Why Genesis Wins This Deal

| Factor | Competitors | Genesis (Jackson AI) |
|--------|------------|---------------------|
| **AI Quality** | GPT-3.5/4o-mini, template fills | Claude Opus-class reasoning — understands nuance, context, tone |
| **Business Knowledge** | Generic or limited profile fields | Deep knowledge base: menus, per-location pricing by time/party size, catering packages, vendor contacts, staff info |
| **Voice Matching** | Template tone at best | Trained on Jackson's actual communication style — reads like him |
| **Channel Coverage** | 1-2 channels max | Reviews + Email + Catering + Social from one AI brain |
| **Language** | English only | Korean + English native — critical for Chinatown clientele and vendors |
| **Pricing Intelligence** | None | Pricing engine with location/time/party-size rules — prevents costly errors |
| **Catering** | None | End-to-end catering quote generation with accurate pricing |
| **Relationship Depth** | Resets every session | Accumulates context over time — switching cost increases naturally |
| **Research Integration** | None | Genesis Research pipeline can feed market intelligence, competitor monitoring |

### Positioning Statement

**For independent restaurant managers** who spend 5+ hours/week on reviews, emails, and catering quotes, **Jackson AI by Genesis** is the only AI assistant that **knows your actual menu, pricing rules, and voice** — replacing 4-5 separate tools with one brain that gets smarter over time.

**Unlike** Reviewly.ai (reviews only), MARA (reviews only), or generic ChatGPT (no business memory), Jackson AI handles **all restaurant communications from one unified knowledge base** with zero hallucination on menus and prices.

---

## 3. Strategic Value for Dimsum GoGo

### Quantified Value

| Value Area | Current State | With Jackson AI | Monthly Value |
|-----------|---------------|----------------|---------------|
| **Manager time on comms** | 5-8 hrs/week | 1-2 hrs/week (review + approve) | ~$860 saved (at $40/hr) |
| **Review response rate** | ~30% (40% unanswered) | 100% | Reputation protection |
| **Review response time** | 2-5 days | <4 hours | Better Google ranking signal |
| **Catering quote accuracy** | Manual, error-prone | 100% rule-based | Prevents $hundreds/event losses |
| **Pricing errors** | Occasional | Zero | Revenue protection |
| **Allergen safety** | Manual checking | AI guardrails + human approval | Legal liability reduction |

**Net ROI at $199/mo:** $860 saved - $199 cost = **$661/month net positive** (3.3x ROI)
**Net ROI at $399/mo:** $860 saved - $399 cost = **$461/month net positive** (2.2x ROI)

### Strategic Value Beyond Cost Savings

1. **Martha Stewart-level catering** — Dim Sum Go Go caters Martha Stewart events. One pricing error or allergen miss at this level = reputation damage worth far more than $399/month.
2. **Google ranking improvement** — Restaurants that respond to 100% of reviews within 24 hours see measurably better local search ranking. This drives new customers.
3. **Bilingual edge** — Korean + English capability serves the Chinatown community better than any English-only tool. Vendor communication in Korean, customer-facing in English.
4. **Competitive moat for the restaurant** — An AI that knows your business deeply becomes a competitive advantage against nearby restaurants still using generic tools or no AI.

---

## 4. Two-Week Pilot Plan

### Pilot Objective

Prove that Jackson AI saves Jackson 3-5 hours/week while maintaining 100% accuracy on menus, pricing, and allergens — with zero unsupervised output.

### Pre-Pilot Requirements (Days -3 to 0)

| Task | Owner | Dependency |
|------|-------|------------|
| Retrieve archived build from LaCie | Genesis | External drive access |
| Jackson confirms interest + grants Google/Gmail access | Founder → Jackson | Client engagement |
| Set up Telegram approval workflow | Genesis | Telegram bot (@Dimsum_gogo_bot) |
| Deploy to production (not localhost) | Genesis | Hosting decision (Railway/Fly.io/VPS) |
| Verify knowledge base accuracy with Jackson | Genesis + Jackson | Menu/pricing data validation |

### Week 1: Review Response Focus

| Day | Activity | Success Criteria |
|-----|----------|-----------------|
| 1-2 | Google Reviews monitoring active. AI generates draft responses → Telegram → Jackson approves/edits → posted. | First 5 reviews handled, Jackson comfortable with flow |
| 3-4 | Yelp review monitoring added (read-only, draft responses for manual posting). Volume ramp. | 10+ reviews processed, approval rate tracked |
| 5-7 | Email draft assistance activated (catering inquiries, vendor emails). | First catering quote generated with correct pricing |

**Week 1 Check-in:** Call/chat with Jackson. Is this saving time? What needs adjustment?

### Week 2: Full Coverage + Measurement

| Day | Activity | Success Criteria |
|-----|----------|-----------------|
| 8-10 | Full channel coverage (reviews + email + catering). Voice refinement based on Week 1 feedback. | >70% draft approval rate (no edits needed) |
| 11-12 | Catering quote stress test — verify pricing rules across party sizes, times, locations. | 100% pricing accuracy |
| 13-14 | Measurement + ROI report. Pilot summary delivered to Jackson + Veronica. | Clear data showing hours saved, accuracy, response metrics |

### Pilot KPIs

| Metric | Target | Measurement |
|--------|--------|-------------|
| Time saved per week | 3-5 hours | Jackson self-report + approval log timestamps |
| Draft approval rate (no edits) | >70% | Approval workflow tracking |
| Review response rate | 100% | Google/Yelp monitoring |
| Review response time | <4 hours | Timestamp tracking |
| Catering quote accuracy | 100% | Manual verification |
| Pricing errors | Zero | Manual verification |
| Allergen hallucinations | Zero | Guardrail monitoring |

### Pilot Exit Criteria

**Convert to paid ($199/mo Starter):** All KPIs met, Jackson confirms value.
**Upgrade path ($399/mo Growth):** Add social media coverage, multi-location support, advanced analytics.
**Walk away:** KPIs missed, Jackson doesn't see value. Honest assessment, no hard sell.

---

## 5. First Deliverable Decision

### First Deliverable: Google Reviews → Telegram Approval Flow

**Why this first:**
1. **Highest pain, lowest complexity** — Jackson's #1 complaint is unanswered reviews. This is the most visible win.
2. **Fastest to prove value** — Review responses are short, measurable, and immediately visible to Jackson.
3. **Telegram is already set up** — Bot exists (@Dimsum_gogo_bot). Approval workflow is the missing piece.
4. **Google Business Profile API is well-documented** — Fastest channel integration to ship.
5. **Sets up the trust loop** — Once Jackson trusts the AI's voice on reviews, expanding to email/catering is natural.

### First Deliverable Scope

```
Google Business Profile API
    ↓ (new review detected)
Jackson AI Engine (knowledge base + voice matching)
    ↓ (draft response generated)
Telegram Bot → Jackson's phone
    ↓ (Jackson approves / edits / rejects)
Google Business Profile API
    ↓ (approved response posted)
```

**Not in first deliverable:** Email, catering quotes, social media, Yelp posting, analytics dashboard. These come in Week 1-2 of pilot.

### Build Estimate

| Component | Status | Work Needed |
|-----------|--------|-------------|
| AI engine + knowledge base | Archived on LaCie | Retrieve + update + deploy |
| Google Business Profile integration | Not built | New build — OAuth + polling + posting |
| Telegram approval workflow | Partially built (bot exists) | Complete approval UX (approve/edit/reject buttons) |
| Production hosting | Not built | Deploy to Railway or Fly.io |
| Allergen guardrails | Researched, not implemented | Implement before pilot |

---

## 6. Pricing Strategy

### Recommended Approach

| Phase | Price | Rationale |
|-------|-------|-----------|
| **2-week pilot** | Free | Prove value, build trust, gather data |
| **Starter** | $199/month | Reviews + email drafts. Conservative entry. 3.3x ROI. |
| **Growth** | $399/month | + catering quotes + social + priority support. 2.2x ROI. |

**vs. competitors:**
- Cheaper than MARA ($49-599) for MORE functionality
- 5x the price of Reviewly ($39.99) but 10x the capability
- Fraction of Birdeye/SOCi ($299-499) which are enterprise overkill

### Upsell Path

- Multi-location support (Dim Sum Go Go has multiple locations)
- Catering CRM integration
- Customer analytics and sentiment trends
- Menu optimization recommendations based on review sentiment

---

## 7. Risk Assessment

| Risk | Probability | Impact | Mitigation |
|------|------------|--------|------------|
| Jackson doesn't respond / loses interest | Medium | Fatal | Founder re-engages with concrete pilot timeline |
| Build artifacts on LaCie are corrupted/incomplete | Low | High | Verify first, rebuild if needed |
| Google Business Profile API access denied | Low | High | Jackson must verify business ownership with Google |
| Allergen hallucination during pilot | Low | Critical | Guardrails + mandatory human approval on every output |
| Yelp blocks automated responses | Medium | Medium | Use Yelp read-only, manual posting for Yelp during pilot |
| Jackson wants features beyond pilot scope | Medium | Low | Clear scope agreement before pilot starts |

---

## 8. Go/No-Go Checklist

Before starting the build:

- [ ] Jackson confirms interest (Founder reaches out)
- [ ] LaCie connected, archived build retrieved and verified
- [ ] Google Business Profile access granted by Jackson
- [ ] Telegram bot access verified
- [ ] Hosting platform selected (Railway recommended — simple, cheap, fast deploy)
- [ ] Pricing/scope agreed with Jackson
- [ ] Allergen guardrail implementation plan reviewed

---

## 9. Bottom Line

**Dimsum GoGo is the perfect first client for Genesis's restaurant AI offering.**

- Real pain (5-8 hrs/week wasted, 40% reviews unanswered, pricing error risk)
- Quantifiable ROI (3.3x at Starter, 2.2x at Growth)
- Prestige reference (Michelin Bib Gourmand, Martha Stewart catering)
- Bilingual advantage (Korean/English in Chinatown — no competitor matches this)
- Existing relationship and build artifacts reduce time-to-pilot

**The play:** Re-engage Jackson with a specific 2-week pilot proposal. First deliverable = Google Reviews → Telegram approval flow. Prove the voice matching and accuracy. Expand from there.

**Genesis's unfair advantage:** Every competitor is a SaaS tool. Genesis is an AI that *knows* the business. The knowledge base depth, Opus-class reasoning, and relationship accumulation create switching costs that grow over time. Jackson AI doesn't just save time — it becomes the restaurant's institutional memory for communications.
