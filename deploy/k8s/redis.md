# Adding Redis to `deploy/k8s` (Zero GCP & Zero Kubernetes Knowledge Assumed)

This guide explains **what Kubernetes and Redis are**, **why plain Kubernetes needs Redis** (while Agent Substrate doesn't), and **how to install and experiment with Redis** inside your `united-k8s` cluster step by step.

---

## 1. Plain-English Glossary (No Prior GCP / K8s Needed)

Think of your GCP setup like an apartment building:

| Term | Plain-English Meaning | In Your `united` Repo |
| :--- | :--- | :--- |
| **GCP Project** | Your billing account & folder in Google Cloud that owns all servers and networks. | `upheld-momentum-518817-e1` (in `deploy/config.env`) |
| **GKE (Google Kubernetes Engine)** | Google's managed service that runs **Kubernetes** (an automated server manager). | The cluster `united-agents` in zone `us-central1-a` |
| **Node** | An actual virtual machine (computer) inside the cluster that provides CPU and RAM. | `c3-standard-4` / `e2-standard-4` VMs |
| **Container** | A packaged app + Python + libraries (like a shipping container) built by Docker. | Your `united` agent image (`deploy/agent/serve.py`) |
| **Pod** | The smallest unit Kubernetes runs — usually **1 container** with its own private IP and RAM. Pods are disposable: if one crashes or restarts, **its RAM is wiped**. | `united-agent-0`, `united-agent-1`, … |
| **Namespace** | A virtual folder inside Kubernetes that isolates one app's pods and network rules from another's. | `united-k8s` (plain K8s agents), `united-model` (Colab relay), `united-substrate` (Substrate) |
| **Service** | A permanent internal DNS name and load balancer in front of pods (because pod IPs change every time a pod restarts). | `redis.united-k8s.svc.cluster.local:6379` |
| **StatefulSet / Deployment** | A controller that tells Kubernetes: *"Always keep N copies of this pod running. If one dies, automatically start a replacement."* | `statefulset/united-agent` in `deploy/k8s/agent.yaml` |
| **NetworkPolicy** | A firewall inside Kubernetes. By default in `united-k8s`, pods are **blocked** from talking to anything except the model relay and DNS. | `NetworkPolicy/united-agent` in `deploy/k8s/agent.yaml` |
| **`kubectl`** | The command-line remote control you run on your Mac to inspect or change your GKE cluster. | Used inside `./deploy.sh` |

---

## 2. What Is Redis, and Why Does Plain Kubernetes Need It?

**Redis** is a very fast **in-memory key-value database** (like a giant Python `dict` that runs in its own server on port `6379` and can be shared by many computers at once).

### The problem in plain Kubernetes (`deploy/k8s`)
Right now, `agent_ui/server.py` stores every user's chat history and memory (`What it remembers` — your words + seen NPIs) in a Python dictionary called `server.CHATS` inside the pod's RAM:

```text
WITHOUT REDIS (2 agent pods behind a load balancer):

  User Turn 1 ("Only look in Texas") ──► Pod 0  (saves "Texas" in Pod 0 RAM)
  User Turn 2 ("Cardiology in Houston?") ──► Pod 1  (Pod 1 RAM is EMPTY! Forgets "Texas")

  Or: Pod 0 restarts during a deploy ──► Pod 0 RAM is WIPED!
```

### How Redis fixes it
Instead of keeping `CHATS` inside each pod's private RAM, **all agent pods read and write to one shared Redis server**:

```text
WITH REDIS:

  User Turn 1 ──► Pod 0 ──► writes chat:<id> to Redis (port 6379)
  User Turn 2 ──► Pod 1 ──► reads  chat:<id> from Redis ──► remembers "Texas"!
```

### What you store in Redis for each chat
Each conversation is one key, e.g. `chat:8f3a1c`, storing JSON with an expiration timer (**TTL**, e.g., 24 hours so old chats clean themselves up):

```json
{
  "model": "agent-model",
  "compaction": "keep_words_and_npis",
  "token_limit": 12000,
  "messages": [
    {"role": "user", "content": "How many neurology providers are in Phoenix, AZ?"},
    {"role": "assistant", "content": "There are 109 neurology providers in Phoenix, AZ."}
  ],
  "seen_npis": ["1982067849", "1003845165"]
}
```

> **Why doesn't `deploy/substrate` need Redis for this?**  
> Agent Substrate gives each user their own stateful **Actor** and snapshots that actor's **entire process RAM** to local disk + Google Cloud Storage (GCS) whenever it goes idle, then restores that RAM on wake-up. Plain Kubernetes doesn't snapshot RAM, so Redis (or Postgres) is the standard way to keep state across pods and restarts.

---

## 3. Two Ways to Run Redis on GCP

| Option | How it works | Cost | Best for |
| :--- | :--- | :--- | :--- |
| **Option A: Redis Pod inside GKE** *(used in this guide)* | Runs the official `redis:7-alpine` container as a Pod inside your existing `united-k8s` namespace. | **$0 extra** (uses your existing GKE nodes) | **Learning Kubernetes**, dev, demos |
| **Option B: Cloud Memorystore for Redis** | Google-managed Redis outside GKE (automatic patching, HA failover, backups). | **~\$35+/month** (always billing) | Real production workloads |

Start with **Option A** below to learn how Kubernetes Pods, Services, and NetworkPolicies work together.

---

## 4. Installing Redis Inside `united-k8s` (Step-by-Step)

### Important: Two Security Rules Already Enabled in `deploy/k8s/agent.yaml`
Before you apply a Redis YAML, notice two strict guardrails in `deploy/k8s/agent.yaml` that trip up most beginners:

1. **Restricted Pod Security (`pod-security.kubernetes.io/enforce: restricted`):**  
   The `united-k8s` namespace refuses to run any container as `root`. Our Redis YAML below runs as non-root user `999` with `allowPrivilegeEscalation: false` and all Linux capabilities dropped so Kubernetes accepts it.
2. **Default-Deny Firewall (`NetworkPolicy`):**  
   `deploy/k8s/agent.yaml` blocks `united-agent` from talking to anything except `united-model:8000` and DNS `:53`. So we also add a `NetworkPolicy` allowing `united-agent` → `redis` on TCP port `6379`.

### Step 1 — Save this manifest as `deploy/k8s/redis.yaml`

```yaml
# 1. Deployment: tells Kubernetes to always keep 1 Redis pod running.
apiVersion: apps/v1
kind: Deployment
metadata:
  name: redis
  namespace: united-k8s
spec:
  replicas: 1
  selector:
    matchLabels:
      app: redis
  template:
    metadata:
      labels:
        app: redis
    spec:
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 999          # standard non-root 'redis' user in redis:7-alpine
        runAsGroup: 999
        fsGroup: 999
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: redis
          image: redis:7-alpine
          # Limit RAM to 200 MB and evict oldest keys (LRU) if full
          args: ["redis-server", "--maxmemory", "200mb", "--maxmemory-policy", "allkeys-lru", "--save", ""]
          ports:
            - name: redis
              containerPort: 6379
          resources:
            requests:
              cpu: 100m
              memory: 128Mi
            limits:
              cpu: 500m
              memory: 256Mi
          readinessProbe:
            exec:
              command: ["redis-cli", "ping"]
            initialDelaySeconds: 3
            periodSeconds: 5
          livenessProbe:
            exec:
              command: ["redis-cli", "ping"]
            initialDelaySeconds: 10
            periodSeconds: 10
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: ["ALL"]
          volumeMounts:
            - name: data
              mountPath: /data
      volumes:
        - name: data
          emptyDir: {}
---
# 2. Service: gives Redis a stable internal DNS name inside the cluster:
#    redis.united-k8s.svc.cluster.local:6379  (or simply "redis:6379" from inside united-k8s)
apiVersion: v1
kind: Service
metadata:
  name: redis
  namespace: united-k8s
spec:
  selector:
    app: redis
  ports:
    - name: redis
      port: 6379
      targetPort: 6379
---
# 3. NetworkPolicy: punch a hole in the united-k8s firewall so ONLY united-agent pods
#    can talk to Redis on port 6379 (and Redis accepts them).
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-agent-to-redis
  namespace: united-k8s
spec:
  podSelector:
    matchLabels:
      app: united-agent
  policyTypes: ["Egress"]
  egress:
    - to:
        - podSelector:
            matchLabels:
              app: redis
      ports:
        - protocol: TCP
          port: 6379
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-redis-ingress
  namespace: united-k8s
spec:
  podSelector:
    matchLabels:
      app: redis
  policyTypes: ["Ingress"]
  ingress:
    - from:
        - podSelector:
            matchLabels:
              app: united-agent
      ports:
        - protocol: TCP
          port: 6379
```

### Step 2 — Point `kubectl` at your GKE cluster and apply `redis.yaml`

Make sure `united-k8s` exists (run `./deploy.sh k8s` first if you haven't), then run:

```zsh
cd /Users/dc/united/deploy

# Uses the kubeconfig that ./deploy.sh created in .work/
export KUBECONFIG="$PWD/.work/kubeconfig"

# Create the Redis Deployment, Service, and NetworkPolicies
kubectl apply -f k8s/redis.yaml

# Wait until the Redis pod is Ready
kubectl rollout status deployment/redis -n united-k8s --timeout=2m

# Verify both Redis and the agent pod are Running
kubectl get pods,svc -n united-k8s
```

You should see something like:
```text
NAME                         READY   STATUS    RESTARTS   AGE
pod/redis-6b9f8d7c4-abcde    1/1     Running   0          20s
pod/united-agent-0           1/1     Running   0          5m

NAME                   TYPE        CLUSTER-IP     EXTERNAL-IP   PORT(S)
service/redis          ClusterIP   10.x.x.x       <none>        6379/TCP
service/united-agent   ClusterIP   None           <none>        8080/TCP
```

---

## 5. Hands-On Learning Lab: Talk to Redis Inside Kubernetes

### Experiment 1 — Run Redis commands directly inside the Redis pod
```zsh
# Open an interactive Redis CLI inside the cluster
kubectl exec -it deployment/redis -n united-k8s -- redis-cli
```

Inside the `127.0.0.1:6379>` prompt, try these commands:
```text
PING                                            # -> PONG
SET chat:alice '{"city":"Phoenix","count":109}' EX 3600
GET chat:alice                                  # -> {"city":"Phoenix","count":109}
TTL chat:alice                                  # -> seconds remaining until auto-delete
KEYS chat:*                                     # -> 1) "chat:alice"
DEL chat:alice                                  # -> (integer) 1
EXIT
```

### Experiment 2 — Verify the agent pod can reach Redis through the `NetworkPolicy`
Run a 1-line Python TCP check from inside `united-agent-0`:

```zsh
kubectl exec -n united-k8s pod/united-agent-0 -- python -c '
import socket
s = socket.create_connection(("redis.united-k8s.svc.cluster.local", 6379), timeout=3)
s.sendall(b"*1\r\n$4\r\nPING\r\n")
print("Redis replied:", s.recv(64).decode().strip())
s.close()
'
```
If it prints `Redis replied: +PONG`, your **DNS (`Service`), Firewall (`NetworkPolicy`), and Pod** are all wired properly!

### Experiment 3 — Watch chat state survive a pod crash/restart
1. Store a fake chat in Redis:
   ```zsh
   kubectl exec deployment/redis -n united-k8s -- redis-cli SET chat:test '{"note":"survived pod restart"}' EX 3600
   ```
2. Delete the agent pod (Kubernetes automatically starts a brand-new `united-agent-0` pod):
   ```zsh
   kubectl delete pod united-agent-0 -n united-k8s
   kubectl wait --for=condition=Ready pod/united-agent-0 -n united-k8s --timeout=2m
   ```
3. Read the key back from the **new** agent pod:
   ```zsh
   kubectl exec -n united-k8s pod/united-agent-0 -- python -c '
   import socket
   s = socket.create_connection(("redis", 6379), timeout=3)
   s.sendall(b"*2\r\n$3\r\nGET\r\n$9\r\nchat:test\r\n")
   print(s.recv(256).decode())
   '
   ```
   The new pod still sees `{"note":"survived pod restart"}` — even though its own RAM started completely empty.

---

## 6. How Your Python App Connects to Redis

1. Pass `REDIS_URL` into `deploy/k8s/agent.yaml` under `containers[0].env`:
   ```yaml
   - {name: REDIS_URL, value: "redis://redis.united-k8s.svc.cluster.local:6379/0"}
   ```
2. Install `redis` in the container (`pip install redis`) and wrap `CHATS` reads/writes:
   ```python
   import json, os, redis

   REDIS_URL = os.environ.get("REDIS_URL")
   r = redis.from_url(REDIS_URL, decode_responses=True) if REDIS_URL else None
   CHAT_TTL_SECONDS = 60 * 60 * 24  # 24 hours

   def load_chat(chat_id: str) -> dict | None:
       if r is None:
           return None
       raw = r.get(f"chat:{chat_id}")
       return json.loads(raw) if raw else None

   def save_chat(chat_id: str, state: dict) -> None:
       if r is not None:
           r.setex(f"chat:{chat_id}", CHAT_TTL_SECONDS, json.dumps(state))
   ```

---

## 7. Upgrading to Managed Redis in Production (Option B: Cloud Memorystore)

If you ever move past learning and want Google to manage Redis (backups, automatic failover if a node dies):

```zsh
# Enable Memorystore API (one-time)
gcloud services enable redis.googleapis.com --project "$PROJECT_ID"

# Create a basic 1 GB Redis instance in the same region as GKE (COSTS MONEY)
gcloud redis instances create united-chat-redis \
  --size=1 \
  --region=us-central1 \
  --tier=basic \
  --project "$PROJECT_ID"

# Get its private IP address
gcloud redis instances describe united-chat-redis \
  --region=us-central1 \
  --project "$PROJECT_ID" \
  --format="value(host,port)"
```
Then set `REDIS_URL=redis://<MEMORYSTORE_IP>:6379/0` in `agent.yaml` and add an egress rule in `NetworkPolicy` for `<MEMORYSTORE_IP>/32` on port `6379`.

---

## 8. Troubleshooting & Cleanup

| Symptom | Likely Cause | Fix |
| :--- | :--- | :--- |
| `Error creating: pods "redis-..." is forbidden: violates PodSecurity "restricted"` | Missing `runAsNonRoot` / `seccompProfile` / `drop: ALL` | Keep the `securityContext` blocks in `redis.yaml` above |
| `TimeoutError` when agent connects to `redis:6379` | `NetworkPolicy` blocked port `6379` | Run `kubectl get networkpolicy -n united-k8s` and confirm `allow-agent-to-redis` and `allow-redis-ingress` exist |
| `ImagePullBackOff` on Redis pod | Cluster can't pull from Docker Hub | Mirror `redis:7-alpine` into your Artifact Registry (`$REPO/redis:7-alpine`) |
| Check Redis logs | — | `kubectl logs deployment/redis -n united-k8s` |
| Remove Redis completely | — | `kubectl delete -f k8s/redis.yaml` |
