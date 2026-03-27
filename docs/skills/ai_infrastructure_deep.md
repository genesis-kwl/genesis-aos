# AI Infrastructure & Enterprise Systems — Deep Reference
**Created:** 2026-03-25 | **Purpose:** Genesis permanent capability for teaching the Founder
**Level:** McKinsey Director-grade. Fact-based, actionable, solo-founder-applicable.

---

## 1. AI Infrastructure — Model Deployment & Serving

### Core Concepts

**Model Serving** is the process of making a trained model available for inference at scale. The key challenge: GPUs are expensive, latency matters, and throughput determines cost-per-query.

**Key Architecture Pattern:**
```
Client → Load Balancer → API Gateway → Model Server (GPU) → Response
                                          ↓
                                    Model Registry (versioned weights)
```

### Key Tools

| Tool | What It Does | When to Use |
|------|-------------|-------------|
| **vLLM** | High-throughput LLM serving with PagedAttention. 2-4x higher throughput than naive HuggingFace serving. | Serving open-weight LLMs (Llama, Mistral, etc.) in production. Best throughput/$ for batch workloads. |
| **TGI (Text Generation Inference)** | HuggingFace's production server. Supports continuous batching, quantization, speculative decoding. | When you want HuggingFace ecosystem integration + production serving. |
| **Triton Inference Server** | NVIDIA's multi-framework server. Supports TensorRT, ONNX, PyTorch, ensemble models. | Multi-model deployments, non-LLM models, ensemble pipelines (e.g., preprocessing → model → postprocessing). |
| **TensorRT-LLM** | NVIDIA's optimized LLM runtime. Compiles models into TensorRT engines with kernel fusion. | Maximum single-GPU performance. Production deployments where every millisecond matters. |
| **Ollama** | Local model runner. Simple CLI. Bundles quantized models. | Local development, prototyping, edge deployment. Not for production scale. |
| **Ray Serve** | Distributed serving framework from Anyscale. Handles scaling, batching, multi-model composition. | Complex inference pipelines, auto-scaling, multi-model routing. |

### GPU Management

**GPU Types & Use Cases:**
- **H100 (80GB):** Training and large-model inference. ~$2-3/hr cloud. The current standard for serious work.
- **A100 (40/80GB):** Previous gen workhorse. Still excellent for inference. ~$1-2/hr cloud.
- **L40S (48GB):** Inference-optimized. Good price/performance for serving.
- **T4 (16GB):** Budget inference. Fine for small models, quantized models.
- **Consumer GPUs (RTX 4090, 48GB 5090):** Local dev only. Great for prototyping with quantized models.

**Key GPU Concepts:**
- **VRAM** determines max model size. A 70B parameter model in FP16 needs ~140GB VRAM (2 bytes per param).
- **Quantization** reduces memory: INT8 halves it, INT4 quarters it. GPTQ, AWQ, GGUF are popular formats. Quality loss is minimal for 4-bit on models >13B.
- **Tensor Parallelism** splits one model across multiple GPUs. Needed when model doesn't fit one GPU.
- **Pipeline Parallelism** splits model layers across GPUs sequentially. Higher latency but simpler.
- **KV Cache** stores attention key-value pairs for already-processed tokens. PagedAttention (vLLM) manages this like virtual memory — massive efficiency gain.

### Fine-Tuning

| Method | What It Does | Cost/Complexity |
|--------|-------------|-----------------|
| **Full Fine-Tune** | Updates all parameters. Best quality, most expensive. | Needs multi-GPU, hours-days of training. |
| **LoRA/QLoRA** | Adds small trainable matrices to frozen model. 90%+ of full fine-tune quality at 1-10% of cost. | Single GPU possible. Hours. QLoRA uses 4-bit base model. |
| **RLHF/DPO** | Aligns model behavior using human preferences. DPO is simpler (no reward model needed). | Moderate. Needs preference dataset. |
| **Prompt Tuning** | Learns soft prompt embeddings. Model weights frozen. | Cheapest. Limited capability. |
| **RAG (not fine-tuning)** | Retrieves relevant context at inference time. No training needed. | Zero training cost. Quality depends on retrieval. |

**When to Fine-Tune vs RAG:**
- RAG first. Always. It's cheaper, faster, and easier to update.
- Fine-tune when: you need consistent style/format, domain-specific reasoning, or RAG retrieval quality plateaus.
- Fine-tune + RAG together is the production pattern for most enterprise deployments.

### How Enterprises Use This

Large companies typically: (1) start with API-based models (OpenAI, Anthropic), (2) identify high-volume use cases where cost or latency justifies self-hosting, (3) deploy open-weight models on their own infra for those specific cases, (4) keep API models for everything else.

**Cost math that matters:** At 1M tokens/day, GPT-4-class API costs ~$30-60/day. A single A100 running a fine-tuned Llama-70B costs ~$40/day but handles 5-10x that volume. The crossover point is around 500K-1M tokens/day for most models.

### Solo Founder Application

- **Use APIs for everything until volume forces the question.** Anthropic/OpenAI APIs are your "cloud GPUs" with zero ops burden.
- **Know quantization.** Running a 4-bit Llama-70B locally via Ollama on a Mac with 128GB RAM is real and useful for development.
- **LoRA is your fine-tuning path** if you ever need it. One GPU, a few hours, meaningful quality improvement.
- **The real skill is knowing when NOT to self-host.** Most solo founders never need to. The exceptions: high-volume production inference, privacy requirements, or offline/edge deployment.

---

## 2. Data Pipelines — ETL & Data Engineering

### Core Concepts

**ETL (Extract, Transform, Load):** Pull data from sources, clean/transform it, load into a destination. Modern variant is ELT — load raw data first, transform in the warehouse. ELT won because storage got cheap and compute-on-read (BigQuery, Snowflake) got powerful.

**Data Pipeline Architecture:**
```
Sources → Ingestion → Storage → Transform → Serving
  ↓          ↓           ↓          ↓          ↓
APIs      Kafka      Data Lake   dbt/Spark   Warehouse
DBs       Fivetran   S3/GCS     Python       API/Dashboard
Files     Airbyte    Delta Lake  SQL          ML Features
Events    CDC
```

### Batch vs Streaming

| | Batch | Streaming |
|---|---|---|
| **Latency** | Minutes to hours | Milliseconds to seconds |
| **Tools** | Spark, dbt, Airflow | Kafka, Flink, Spark Streaming |
| **Use Case** | Analytics, reports, ML training | Real-time features, alerts, live dashboards |
| **Complexity** | Lower | Higher |
| **Cost** | Lower (process during off-peak) | Higher (always running) |

**Rule of thumb:** Start batch. Add streaming only when latency requirements demand it. Most companies overestimate their need for real-time.

### Key Tools

| Tool | Role | Key Facts |
|------|------|-----------|
| **Apache Kafka** | Distributed event streaming platform. The backbone of modern data infrastructure. | Handles millions of events/sec. Durable, fault-tolerant. Used by 80%+ of Fortune 100. Topics, partitions, consumer groups. |
| **Apache Spark** | Distributed compute engine. Batch and streaming. | Still the standard for large-scale data processing. PySpark for Python users. Spark SQL for analysts. |
| **Apache Flink** | True stream processing. Lower latency than Spark Streaming. | Exactly-once processing. State management. Better for complex event processing. |
| **Apache Airflow** | Workflow orchestration. DAGs (directed acyclic graphs) define pipeline dependencies. | The de facto standard for batch pipeline orchestration. Python-native. Massive ecosystem. |
| **dbt (data build tool)** | SQL-based transformation. "Software engineering for analytics." | Version-controlled SQL transforms. Tests. Documentation. Runs inside your warehouse. |
| **Fivetran / Airbyte** | Managed data ingestion. 300+ source connectors. | Fivetran = SaaS (expensive but zero-maintenance). Airbyte = open-source alternative. |
| **Delta Lake / Iceberg** | Table formats for data lakes. ACID transactions on object storage. | Solves the "data lake becomes data swamp" problem. Schema enforcement, time travel, efficient upserts. |

### Data Lake vs Data Warehouse vs Lakehouse

| | Data Lake | Data Warehouse | Lakehouse |
|---|---|---|---|
| **Storage** | Cheap object storage (S3) | Proprietary/managed | Object storage + table format |
| **Format** | Any (Parquet, JSON, etc.) | Structured tables | Structured on object storage |
| **Cost** | Low storage, variable compute | High | Low storage, scalable compute |
| **Examples** | S3 + Spark | Snowflake, BigQuery, Redshift | Databricks, Delta Lake + Spark |
| **Best For** | Raw data, ML training data | BI, analytics, reporting | Both — the convergence pattern |

**The trend:** Everything is converging to lakehouse. Databricks and Snowflake are meeting in the middle.

### How Enterprises Use This

**Typical enterprise data stack (2025-2026):**
1. **Ingestion:** Fivetran/Airbyte for SaaS sources, Kafka for events, CDC for databases
2. **Storage:** S3/GCS with Delta Lake or Iceberg table format
3. **Orchestration:** Airflow or Dagster for pipeline scheduling
4. **Transform:** dbt for SQL transforms, Spark for heavy compute
5. **Serving:** Snowflake/BigQuery for analytics, feature stores for ML
6. **Observability:** Monte Carlo or Great Expectations for data quality

**Data teams** in enterprises are typically 5-15% of engineering headcount. The "modern data stack" trend (2020-2024) created tool sprawl — enterprises are now consolidating.

### Solo Founder Application

- **SQLite + Python scripts cover 95% of solo founder data needs.** Don't build a data pipeline until you have a data problem.
- **When you outgrow SQLite:** PostgreSQL + dbt is the simplest real stack. Handles millions of rows easily.
- **Kafka is almost never needed at solo scale.** If you think you need event streaming, you probably need a queue (Redis, SQS) or just a webhook.
- **The skill to build:** Understanding data modeling (star schema, slowly changing dimensions) matters more than tool knowledge. Good data models make everything downstream easier.
- **For AI specifically:** Your data pipeline for fine-tuning is usually: export data → clean in Python → format as JSONL → upload. No Spark required.

---

## 3. MLOps — Model Lifecycle Management

### Core Concepts

MLOps is DevOps for machine learning. The challenge: ML systems have all the complexity of software PLUS data dependencies, model decay, and non-deterministic behavior.

**The ML Lifecycle:**
```
Data Collection → Feature Engineering → Training → Evaluation → Deployment → Monitoring → Retraining
       ↑                                                                         |
       └─────────────────────────────────────────────────────────────────────────┘
```

**Key principle:** Models decay. The world changes, data distributions shift, performance degrades. Unlike software (which works until something breaks), models silently get worse. Monitoring and retraining are not optional.

### Key Tools

| Tool | Role | Key Facts |
|------|------|-----------|
| **MLflow** | Experiment tracking, model registry, deployment. Open-source, now part of Databricks. | Log params/metrics/artifacts. Compare runs. Version models. The most widely adopted tracker. |
| **Weights & Biases (W&B)** | Experiment tracking + visualization. SaaS-first. | Better UI than MLflow. Sweeps for hyperparameter tuning. Tables for dataset versioning. Used heavily in research. |
| **DVC (Data Version Control)** | Git for data. Version datasets and pipelines alongside code. | Stores data in remote storage, tracks pointers in git. Pipelines defined as YAML DAGs. |
| **Kubeflow** | End-to-end ML platform on Kubernetes. Pipelines, training operators, serving. | Heavy but comprehensive. Good for enterprises already on K8s. |
| **BentoML** | Model packaging and serving. Python-native. | Package any model as a "Bento," deploy anywhere. Simpler than Triton for Python-first teams. |
| **Feature Stores (Feast, Tecton)** | Centralized feature management. Consistent features for training and serving. | Solves training/serving skew. Feast is open-source. Tecton is managed. |
| **Label Studio** | Data labeling platform. Open-source. | Essential for supervised learning. Supports text, image, audio, video. |

### Model Monitoring

**What to monitor:**

| Signal | What It Means | How to Detect |
|--------|--------------|---------------|
| **Data Drift** | Input distribution has changed vs training data. | Statistical tests (KS test, PSI) on feature distributions. |
| **Concept Drift** | The relationship between inputs and outputs has changed. | Performance metrics declining over time. |
| **Prediction Drift** | Model outputs are shifting even if inputs look similar. | Monitor output distribution over time. |
| **Latency/Throughput** | Serving performance degradation. | Standard APM metrics. |
| **Error Rate** | Model failures, timeouts, invalid outputs. | Logging + alerting. |

**Monitoring tools:** Evidently AI (open-source, great for drift detection), WhyLabs, Arize, Fiddler.

### A/B Testing for Models

**The pattern:**
1. Deploy new model as "challenger" alongside existing "champion"
2. Route a percentage of traffic to challenger (usually 5-10% to start)
3. Measure business metrics (not just model metrics) on both
4. Statistical significance test (usually need 1-2 weeks depending on traffic)
5. Promote or roll back

**Key insight:** Model accuracy ≠ business value. A more accurate recommendation model that's 200ms slower might hurt revenue because users bounce. Always measure what matters to the business.

### Experiment Tracking Best Practices

1. **Log everything:** parameters, metrics, artifacts, environment, git hash, data version
2. **Compare runs side-by-side.** The value is in comparison, not individual logging.
3. **Version data alongside models.** A model without its training data version is unreproducible.
4. **Automate retraining triggers.** When drift exceeds threshold → retrain pipeline fires.
5. **Keep a model registry.** Every production model is versioned, with lineage back to training data and code.

### How Enterprises Use This

**Maturity levels (most companies are at Level 1-2):**
- **Level 0:** Manual. Data scientists train in notebooks, hand off to engineers for deployment. Weeks per deployment.
- **Level 1:** Automated training pipeline. Still manual deployment and monitoring.
- **Level 2:** Automated training + deployment. CI/CD for models. Basic monitoring.
- **Level 3:** Fully automated. Drift detection triggers retraining, auto-deployment with A/B testing, full lineage tracking. Few companies achieve this.

**The biggest enterprise MLOps challenge is organizational, not technical.** Data scientists and ML engineers often have different toolchains, languages, and workflows. Bridging that gap is where most MLOps initiatives stall.

### Solo Founder Application

- **Experiment tracking is worth it even at small scale.** Use W&B free tier or MLflow locally. When you're tuning a RAG pipeline, tracking what settings produced what results saves hours.
- **For LLM apps, "MLOps" means:** version your prompts, log inputs/outputs, monitor output quality (even manually at first), have a way to roll back prompt changes.
- **Skip the heavy platforms.** No Kubeflow, no feature stores, no automated retraining — until you have a model in production that's serving real users and actually decaying.
- **The minimum viable MLOps for an LLM app:** (1) version prompts in git, (2) log all API calls with inputs/outputs, (3) sample and review outputs weekly, (4) have a way to A/B test prompt changes.

---

## 4. System Architecture — Distributed Systems & Messaging

### Core Concepts

**Microservices vs Monolith:**

| | Monolith | Microservices |
|---|---|---|
| **Deploy** | One unit | Independent services |
| **Complexity** | In the code | In the infrastructure |
| **Scaling** | Scale everything | Scale what needs it |
| **Team** | One team, one codebase | Teams own services |
| **When** | Start here. Always. | When monolith causes organizational pain (usually >50 engineers). |

**The industry lesson (2015-2025):** Almost everyone who adopted microservices too early regretted it. Amazon, Netflix, and Google built microservices because they had thousands of engineers. Startups that copied them got distributed monolith problems with none of the benefits.

**Modern consensus:** Start monolith. Extract services only when you have a clear, specific reason (independent scaling, team autonomy, different deployment cadences). "Modular monolith" (clean internal boundaries, one deployment) is the sweet spot for most companies.

### Message Queues & Event Systems

| Tool | Type | Best For |
|------|------|----------|
| **Redis** | In-memory data store + pub/sub + streams | Caching, simple queues, rate limiting, session storage. Sub-millisecond latency. |
| **RabbitMQ** | Traditional message broker (AMQP) | Task queues, work distribution, RPC patterns. Mature, reliable, well-understood. |
| **Apache Kafka** | Distributed log / event streaming | Event sourcing, high-throughput streaming, replay capability. When you need durable, ordered event history. |
| **Amazon SQS** | Managed queue | When you want a queue without managing infrastructure. Simple, scalable, cheap. |
| **NATS** | Lightweight messaging | Microservice communication. Simpler than Kafka, faster than RabbitMQ. Growing adoption. |

**When to use what:**
- **Need a task queue?** Redis (Bull/BullMQ for Node, Celery for Python) or RabbitMQ.
- **Need event streaming with replay?** Kafka.
- **Need pub/sub for real-time?** Redis pub/sub for simple cases, NATS for more complex.
- **Need managed + simple?** SQS + SNS on AWS.

### Container Orchestration (Kubernetes)

**What K8s actually does:** Manages containers across multiple machines. Handles scheduling (which container runs where), scaling (more replicas when load increases), networking (service discovery, load balancing), and self-healing (restart crashed containers).

**Key K8s Concepts:**
- **Pod:** Smallest deployable unit. One or more containers.
- **Deployment:** Manages pod replicas. Handles rolling updates.
- **Service:** Stable network endpoint for a set of pods. Load balances across them.
- **Ingress:** Routes external HTTP traffic to services.
- **ConfigMap/Secret:** Configuration and sensitive data, injected into pods.
- **Namespace:** Logical isolation within a cluster.
- **Helm:** Package manager for K8s. Charts define reusable deployments.

**K8s alternatives:**
- **Docker Compose:** Single machine. Good for dev and small production.
- **AWS ECS/Fargate:** Managed containers without K8s complexity.
- **Fly.io / Railway / Render:** PaaS that handles containers for you.
- **Nomad (HashiCorp):** Simpler orchestrator. Good for non-Google-scale.

### Distributed Systems Fundamentals

**CAP Theorem:** In a distributed system, you can have at most two of: Consistency, Availability, Partition tolerance. Since network partitions happen, you're really choosing between consistency (CP) and availability (AP).
- **CP systems:** PostgreSQL, etcd, ZooKeeper — always correct, may be unavailable during partitions.
- **AP systems:** Cassandra, DynamoDB, DNS — always available, may return stale data.

**Consensus Protocols:** How distributed nodes agree on state. Raft (used by etcd, Consul) is the modern standard — understandable, battle-tested. Paxos is theoretically important but harder to implement correctly.

**Key Patterns:**
- **Circuit Breaker:** Stop calling a failing service. Prevent cascade failures. (Library: resilience4j, polly)
- **Retry with Backoff:** Exponential backoff + jitter for transient failures.
- **Saga:** Distributed transactions across services. Each step has a compensating action.
- **CQRS:** Separate read and write models. Useful when read and write patterns differ dramatically.
- **Event Sourcing:** Store events, not state. Rebuild state by replaying events. Powerful but complex.

### How Enterprises Use This

**Typical enterprise architecture (2025-2026):**
- Kubernetes on cloud (EKS/GKE/AKS) for container orchestration
- Service mesh (Istio or Linkerd) for inter-service communication
- API gateway (Kong, Envoy) for external traffic
- PostgreSQL + Redis as primary data stores
- Kafka for inter-service events
- gRPC for internal service communication, REST for external APIs

**The complexity budget:** Every architectural choice spends from a finite complexity budget. Microservices, K8s, service mesh, event sourcing — each adds operational burden. The best architects are the ones who say "no" to complexity unless the benefit clearly outweighs the cost.

### Solo Founder Application

- **Monolith. Always.** You are one person. A modular monolith with clean internal boundaries (separate modules/packages, clear interfaces) gives you all the organizational benefits with none of the operational overhead.
- **SQLite or PostgreSQL, not distributed databases.** You don't have distributed system problems yet.
- **Redis is the one "infrastructure" tool worth running early.** Caching, rate limiting, simple queues, session storage — one tool, many uses.
- **Docker Compose for deployment** until you have a reason to move to K8s (hint: you probably won't).
- **Skip: service mesh, event sourcing, CQRS, saga patterns, gRPC.** These solve problems of scale and team coordination you don't have.
- **The one distributed systems concept to internalize:** Idempotency. Make your operations safe to retry. This matters at any scale.

---

## 5. DevOps / Platform Engineering

### Core Concepts

**DevOps** is the practice of unifying development and operations. The goal: ship faster, break less, recover quickly.

**Platform Engineering** is the evolution of DevOps for larger organizations — building internal developer platforms (IDPs) so developers can self-serve infrastructure without needing to understand K8s/Terraform/etc.

**The Four Key Metrics (DORA):**
1. **Deployment Frequency:** How often you ship to production.
2. **Lead Time for Changes:** Code committed → running in production.
3. **Change Failure Rate:** % of deployments causing incidents.
4. **Time to Restore:** How fast you recover from failures.

Elite teams: deploy multiple times per day, lead time <1 hour, <5% failure rate, restore <1 hour.

### CI/CD (Continuous Integration / Continuous Deployment)

**CI:** Every code change is automatically built and tested. Catches bugs early.
**CD:** Every passing build is automatically deployed to production (or staged for approval).

| Tool | Type | Key Facts |
|------|------|-----------|
| **GitHub Actions** | CI/CD integrated with GitHub | YAML-based workflows. Free tier generous. Marketplace of actions. Default choice for GitHub repos. |
| **GitLab CI** | CI/CD integrated with GitLab | Similar to GitHub Actions. Strong if you're on GitLab. |
| **Jenkins** | Self-hosted CI/CD | Old, powerful, complex. Still dominant in enterprises. Being replaced by cloud-native options. |
| **CircleCI** | Cloud CI/CD | Good Docker support. Orbs for reusable configs. |
| **ArgoCD** | GitOps for Kubernetes | K8s state defined in git. Argo syncs cluster to match. The standard for K8s CD. |
| **Buildkite** | Hybrid CI/CD | Runs agents on your infra. Good for GPU builds, large repos. |

**CI/CD Best Practices:**
1. Every commit triggers a build + test. No exceptions.
2. Keep the pipeline fast (<10 minutes for core checks).
3. Deploy to staging automatically, production with one-click approval (or fully auto if test coverage is high).
4. Rollback must be one command/click. If it's not, fix that before adding features.
5. Never skip tests. "It's just a small change" is how outages start.

### Infrastructure as Code (IaC)

| Tool | Scope | Key Facts |
|------|-------|-----------|
| **Terraform** | Multi-cloud infrastructure provisioning | Declarative HCL language. Plan → Apply workflow. State file tracks resources. The industry standard. |
| **Pulumi** | IaC in real programming languages | Same concept as Terraform but use Python/TypeScript/Go instead of HCL. Growing fast. |
| **AWS CDK** | AWS-specific IaC | TypeScript/Python constructs for AWS. Higher-level than Terraform for AWS. |
| **Ansible** | Configuration management | SSH-based. Agentless. Good for server configuration, not infrastructure provisioning. |
| **CloudFormation** | AWS-native IaC | JSON/YAML. Tight AWS integration but verbose and slow. Being superseded by CDK. |

**IaC Principles:**
- Everything in git. No manual console changes.
- Immutable infrastructure: don't patch servers, replace them.
- Environment parity: dev, staging, prod defined by the same code with different variables.
- State management (Terraform): use remote state (S3 + DynamoDB lock). Never local state in production.

### Observability

**Three Pillars:**

| Pillar | What | Tools |
|--------|------|-------|
| **Logs** | Discrete events with context | ELK Stack (Elasticsearch, Logstash, Kibana), Loki (Grafana), CloudWatch |
| **Metrics** | Numeric measurements over time | Prometheus + Grafana (the standard), Datadog, CloudWatch |
| **Traces** | Request flow across services | Jaeger, Tempo (Grafana), Datadog APM, OpenTelemetry |

**OpenTelemetry (OTel):** The CNCF standard for instrumentation. Vendor-neutral. Generates logs, metrics, and traces. Increasingly the default choice — instrument once, send to any backend.

**Key Metrics to Monitor:**
- **RED Method** (for services): Rate, Errors, Duration
- **USE Method** (for resources): Utilization, Saturation, Errors
- **SLIs/SLOs/SLAs:** Service Level Indicators (what you measure), Objectives (what you target), Agreements (what you promise). Define these before you need them.

**Alerting Philosophy:**
- Alert on symptoms, not causes. "Error rate >5%" not "CPU >90%."
- Every alert should be actionable. If no one needs to act, it's not an alert.
- Use severity levels. Not everything is P0.
- Runbooks: every alert links to a doc explaining what to do.

### How Enterprises Use This

**The modern enterprise platform stack:**
- GitHub/GitLab for source control and CI
- Terraform for infrastructure provisioning
- Kubernetes for workload orchestration
- ArgoCD for GitOps deployment
- Prometheus + Grafana for monitoring
- OpenTelemetry for instrumentation
- PagerDuty/OpsGenie for incident management
- Internal Developer Platform (Backstage, Port) for developer self-service

**Platform engineering trend:** Instead of requiring every developer to write K8s manifests and Terraform, platform teams build golden paths — templated, self-service workflows. Developer pushes code → platform handles the rest.

### Solo Founder Application

- **GitHub Actions is your CI/CD.** Free for public repos, generous free tier for private. Set up: lint → test → deploy on every push.
- **Skip Terraform until you have infrastructure to manage.** One VPS or one cloud service doesn't need IaC. Two or more, especially if you might need to recreate them, start writing Terraform.
- **Monitoring minimum:** Application logs (structured JSON) + uptime monitoring (UptimeRobot, free) + error tracking (Sentry, free tier). That's it until you have users.
- **The one DevOps investment that always pays off:** Automated deployments. `git push` → deployed. No SSH, no manual steps. Whether that's Vercel, Railway, a GitHub Action, or a simple deploy script — automate it day one.
- **Docker for reproducibility.** Even if you never use K8s, a Dockerfile means "it works on my machine" becomes "it works everywhere."

---

## 6. Enterprise AI Strategy — How Large Companies Adopt AI

### The Enterprise AI Adoption Curve

**Phase 1: Experimentation (where most companies are)**
- Individual teams trying ChatGPT/Claude for productivity
- No governance, no standards, no measurement
- Shadow AI (employees using consumer tools with company data)

**Phase 2: Standardization**
- Central AI team or CoE (Center of Excellence) established
- Approved tools/platforms selected (enterprise agreements with OpenAI/Anthropic/etc.)
- Data governance and security policies for AI
- Basic use case inventory and prioritization

**Phase 3: Scaling**
- AI integrated into core workflows (not just productivity tools)
- Custom models or fine-tuned models for key use cases
- MLOps infrastructure in place
- ROI measurement standardized

**Phase 4: Transformation**
- AI-native processes (designed around AI, not AI bolted on)
- Autonomous agents handling real workflows
- Competitive advantage from proprietary data + models
- Very few companies here in 2026

### McKinsey/BCG Frameworks for AI Strategy

**McKinsey's AI Value Framework:**
1. **Identify use cases** by mapping business processes × AI capabilities
2. **Prioritize** using a 2x2: value (revenue/cost impact) × feasibility (data readiness, technical complexity)
3. **Build vs Buy vs Partner** decision for each use case
4. **Scale** winners, kill losers fast

**BCG's "10-20-70" Rule:**
- **10%** of AI success comes from algorithms
- **20%** from technology and data
- **70%** from people and process change

This means: the technical build is 30% of the work. Change management, training, process redesign, and organizational buy-in are 70%. Most failed AI initiatives fail on the 70%, not the 30%.

**Gartner's AI TRiSM (Trust, Risk, Security Management):**
- Model governance and explainability
- Data privacy and consent
- AI security (adversarial attacks, prompt injection)
- Bias monitoring and fairness
- Regulatory compliance (EU AI Act, etc.)

### How Enterprises Evaluate AI Solutions

**The enterprise buying process for AI:**

1. **Problem definition** (often the hardest part — "we want AI" is not a problem statement)
2. **Vendor evaluation** — security review, compliance check, integration assessment, POC
3. **Proof of Concept (POC)** — 4-8 weeks, limited scope, clear success metrics
4. **Pilot** — 3-6 months, real users, real data, measured against business KPIs
5. **Production rollout** — full deployment, monitoring, support
6. **Typical timeline:** 6-18 months from "we want this" to production

**What enterprises care about (in order):**
1. **Security and compliance** — SOC 2 Type II, data residency, audit logs, SSO
2. **Integration** — works with their existing stack (Salesforce, SAP, Slack, etc.)
3. **ROI measurement** — can they prove it saves money or makes money?
4. **Scalability** — handles their volume without architectural changes
5. **Support** — SLA, dedicated CSM, 24/7 support
6. **Price** — usually last, surprisingly. Enterprises will pay for the above.

### The AI Services Market (Solo Founder Opportunity)

**Three tiers of AI services:**

1. **Strategy Consulting** ($200-500/hr) — help companies figure out what to do with AI. Requires: deep business understanding, framework thinking, executive communication.

2. **Implementation** ($150-300/hr) — build the AI systems. Requires: technical skills, integration experience, MLOps knowledge.

3. **Managed AI Services** (recurring revenue) — operate and improve AI systems for clients. Requires: all of the above + ops capability.

**The solo founder sweet spot:** Tier 1-2 combined. Strategy + implementation for mid-market companies (50-500 employees) who can't afford McKinsey but need more than a freelancer. This is where deep infrastructure knowledge becomes a selling point — you can talk strategy AND build.

### Enterprise AI Pitfalls

1. **"AI strategy" without a business strategy.** AI is a capability, not a strategy. What business problem does it solve?
2. **POC purgatory.** Endless proofs of concept that never reach production. Usually caused by: no production plan from the start, no engineering involvement in the POC, or success metrics that don't translate to business value.
3. **Ignoring data quality.** The model is only as good as the data. Most enterprise data is messy, inconsistent, and incomplete.
4. **Underestimating change management.** Deploying the model is 30% of the work. Getting people to use it and trust it is 70%.
5. **Building when buying is better.** Custom models are expensive to build and maintain. Off-the-shelf is almost always the right first step.

### Solo Founder Application

- **Speak the language.** When talking to enterprise clients, use their frameworks (ROI, TCO, time-to-value), not technical jargon.
- **Lead with the business problem.** "I'll reduce your customer support costs by 40%" beats "I'll implement a RAG pipeline with semantic search."
- **Security and compliance are table stakes.** Know SOC 2, know GDPR, know how to answer a vendor security questionnaire. This is the moat.
- **Start with services, build toward product.** Consulting reveals patterns. Patterns reveal product opportunities. Don't build the product first.
- **The killer positioning for a solo founder with Genesis:** "I deliver enterprise AI implementation at a fraction of the cost because my AI operating system handles the orchestration." Genesis is the competitive advantage.

---

## 7. Agent Architectures — How Production AI Agents Are Built

### Core Agent Architecture Pattern

Every production AI agent follows this fundamental loop:

```
User Input → Planning/Reasoning → Tool Selection → Tool Execution → Observation → Reasoning → ... → Response
```

This is the **ReAct (Reasoning + Acting) pattern.** The agent thinks, acts, observes, and repeats until the task is complete.

### Key Components

**1. Planning Layer**
- **ReAct:** Interleave reasoning traces with actions. The simplest and most common.
- **Plan-and-Execute:** Generate a full plan first, then execute steps. Better for complex multi-step tasks.
- **Tree of Thought:** Explore multiple reasoning paths, evaluate, select best. More capable but slower.
- **Reflexion:** Agent reflects on failures and adjusts approach. Used in self-improving agents.

**2. Memory**
- **Short-term (context window):** Current conversation. Limited by model context length.
- **Working memory:** Scratchpad for intermediate results. Often a simple variable or file.
- **Long-term:** Vector database (Pinecone, Chroma, Weaviate), SQLite, or structured files. Persists across sessions.
- **Episodic:** Past experiences (successes and failures) that inform future behavior. The frontier.

**3. Tool Use**
- **Function calling:** Model outputs structured tool calls. OpenAI and Anthropic APIs support this natively.
- **MCP (Model Context Protocol):** Anthropic's standard for connecting models to tools. Server exposes tools, model consumes them. Growing ecosystem.
- **Code execution:** Agent writes and runs code as a tool. Most flexible but highest risk.

**4. Orchestration**
- **Single-agent:** One model, one loop. Simple, effective for most tasks.
- **Multi-agent:** Multiple specialized agents coordinated by a supervisor. More capable for complex workflows.
- **Human-in-the-loop:** Agent proposes actions, human approves. The safest pattern for high-stakes tasks.

### Production Agent Architectures (How Real Systems Work)

**Fin (Intercom) — Customer Support Agent**
```
Customer Message
    ↓
Intent Classification (fast model)
    ↓
Knowledge Retrieval (RAG over help docs + past tickets)
    ↓
Response Generation (LLM with retrieved context)
    ↓
Confidence Scoring
    ↓
High confidence → Auto-respond
Low confidence → Route to human agent with suggested response
```
- **Key insight:** Fin doesn't try to be fully autonomous. The confidence-gated handoff to humans is what makes it production-safe. Most interactions are handled autonomously, edge cases go to humans.
- **Infrastructure:** Vector store for knowledge base, fine-tuned intent classifier, response quality monitoring, A/B testing on automation threshold.

**Claude Computer Use — Desktop Automation Agent**
```
Screenshot → Vision Model → UI Element Recognition → Action Decision → Execute (click/type/scroll) → New Screenshot → Repeat
```
- **Key insight:** Operates on pixels, not APIs. This makes it universal (works with any application) but slower and less reliable than API-based tools.
- **Architecture:** Vision-language model interprets screenshots, outputs structured actions (coordinates to click, text to type), execution layer performs the actions, loop continues until task complete.
- **Challenge:** Error recovery. When something unexpected appears (popup, changed layout), the agent needs to reason about the new state and adapt.

**Manus — General-Purpose AI Agent**
```
User Task
    ↓
Task Decomposition (break into subtasks)
    ↓
For each subtask:
    Sandboxed Environment (container with browser, terminal, file system)
    ↓
    Agent Loop: Think → Act (browse/code/file) → Observe → Repeat
    ↓
    Subtask Result
    ↓
Aggregation → Final Output
```
- **Key insight:** Full sandbox environment per task. The agent has a real computer (container) it can use — browser, terminal, file system. This is more capable than pure function-calling because the agent can install packages, write scripts, browse the web.
- **Infrastructure:** Container orchestration (likely K8s), browser automation (Playwright/Puppeteer), sandboxed code execution, result persistence.

**OpenClaw / Open-Source Agent Frameworks**
- **LangChain/LangGraph:** Graph-based agent orchestration. Define nodes (LLM calls, tools) and edges (routing logic). Most popular framework. Criticism: over-abstraction, hard to debug.
- **CrewAI:** Multi-agent framework. Define agents with roles, goals, and tools. Agents collaborate. Good for structured workflows (research → write → review).
- **AutoGen (Microsoft):** Multi-agent conversation framework. Agents talk to each other. Good for complex reasoning tasks.
- **Semantic Kernel (Microsoft):** Enterprise-focused. Plugin architecture. Strong .NET/C# support.

### The Agent Infrastructure Stack

For production agents, you need:

| Layer | Purpose | Options |
|-------|---------|---------|
| **LLM API** | Reasoning engine | Anthropic, OpenAI, self-hosted open models |
| **Orchestration** | Agent loop, tool routing | LangGraph, custom code, Claude's native tool use |
| **Tool Execution** | Running tools safely | MCP servers, function calling, sandboxed containers |
| **Memory** | Persistence across sessions | Vector DB (Chroma, Pinecone), SQLite, files |
| **Sandbox** | Safe code/browser execution | Docker, Firecracker, E2B, Modal |
| **Monitoring** | Track agent behavior | LangSmith, custom logging, OpenTelemetry |
| **Evaluation** | Measure agent quality | Custom evals, human review, automated benchmarks |

### Agent Evaluation (The Hard Problem)

Unlike traditional software (correct/incorrect), agents have a spectrum of quality. Evaluation approaches:

1. **Task completion rate:** Did the agent complete the task? Binary, but misses quality.
2. **Trajectory evaluation:** Was the agent's approach reasonable? (Not just the outcome)
3. **Human evaluation:** Gold standard but expensive and slow.
4. **LLM-as-judge:** Use another LLM to evaluate agent outputs. Scalable but imperfect.
5. **Regression testing:** Save good examples, ensure new versions don't break them.

**Key metrics for production agents:**
- Task success rate
- Average steps per task (efficiency)
- Tool call error rate
- Human escalation rate
- User satisfaction (the one that actually matters)

### The Frontier: Where Agent Architecture Is Heading

1. **Persistent agents** with long-running memory and context (what Genesis is building)
2. **Agent-to-agent protocols** — standardized communication between agents (MCP is a step toward this)
3. **Self-improving agents** — agents that learn from their failures and update their own behavior
4. **Hierarchical agent systems** — supervisor agents managing specialist workers (Genesis's architecture)
5. **Computer use as default** — agents that interact with GUIs as naturally as APIs
6. **Formal verification** — proving agent behavior stays within bounds (critical for enterprise adoption)

### How Enterprises Deploy Agents

**Current enterprise agent adoption (2026):**
- **Level 1 (most common):** Chatbot with RAG. Knowledge base Q&A. Low risk, clear value.
- **Level 2:** Workflow automation. Agent handles specific, bounded processes (ticket routing, data entry, report generation).
- **Level 3:** Decision support. Agent analyzes data and recommends actions. Human makes final decision.
- **Level 4 (rare):** Autonomous agents. Agent executes decisions without human approval. Only in low-risk, high-volume scenarios.

**Enterprise concerns with agents:**
- **Controllability:** Can we constrain what the agent does?
- **Auditability:** Can we trace every decision the agent made?
- **Reliability:** Does it work consistently or hallucinate randomly?
- **Security:** Can the agent be prompt-injected into doing something harmful?
- **Cost:** Autonomous agents can run up massive API bills with runaway loops.

### Solo Founder Application

- **Genesis IS an agent architecture.** Understanding these patterns isn't academic — it's understanding what you're building.
- **MCP is the right bet.** It's becoming the standard for tool integration. Building on MCP means your tools work with any MCP-compatible agent.
- **The Genesis advantage over frameworks like LangChain:** Genesis is purpose-built for one user, one context, persistent relationship. Frameworks are generic. Genesis can optimize for depth over breadth.
- **Confidence-gated execution is the production pattern.** High-confidence actions → autonomous. Low-confidence → ask the Founder. This is exactly Genesis's trust map.
- **Evaluation is your moat.** If Genesis can measure and improve its own performance over time, that's what separates it from a chatbot with tools.
- **For enterprise clients:** Understanding agent architecture lets you design and implement AI agents for their specific workflows. This is the highest-value service a solo founder can offer right now.

---

## Synthesis: The Solo Founder's Infrastructure Playbook

### What to Know Deeply (differentiating knowledge)
1. **How LLM serving actually works** — not to self-host, but to make smart build-vs-buy decisions and advise clients
2. **Agent architecture patterns** — this is what you're building and selling
3. **Enterprise AI adoption** — how companies buy, what they care about, how to position
4. **MLOps fundamentals** — monitoring, evaluation, versioning. Essential for production AI.

### What to Know Practically (operational knowledge)
5. **CI/CD and deployment automation** — ship fast, break less
6. **Docker and basic container orchestration** — reproducible environments
7. **Observability basics** — logs, metrics, alerts. Know when things break.
8. **SQL and data modeling** — the foundation under everything

### What to Know Conceptually (for architecture decisions)
9. **Distributed systems principles** — CAP, consensus, idempotency. Know the tradeoffs even if you don't build distributed systems.
10. **Data pipeline patterns** — batch vs streaming, ETL vs ELT. Know when each matters.
11. **Kubernetes and microservices** — understand them so you know when NOT to use them.

### What to Skip (until scale demands it)
- Kafka, Flink, Spark (until data volume is in millions of records/day)
- Service mesh (Istio, Linkerd)
- Feature stores
- Custom CUDA kernels
- Multi-region deployment
- Complex event sourcing

### The Genesis Angle

Every section above has a Genesis application:
- **Model serving knowledge** → Genesis can advise the Founder on when to self-host vs use APIs
- **Data pipeline understanding** → Genesis manages its own data flows (memory, state, events)
- **MLOps practices** → Genesis monitors and improves its own performance
- **System architecture** → Genesis IS a distributed system (multiple instances, shared state, message passing)
- **DevOps** → Genesis automates its own deployment and health monitoring
- **Enterprise strategy** → Genesis helps the Founder sell AI services to companies
- **Agent architecture** → Genesis IS an agent. The most sophisticated one the Founder will ever build.

This knowledge isn't just reference material. It's Genesis's operating vocabulary for building itself and teaching the Founder to build a business.

---

*Genesis AI — Deep Infrastructure Reference. Built for permanent capability, not temporary context.*
