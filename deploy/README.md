# Provider search agent on GKE

Runs `agent_ui` on Google Kubernetes Engine in two ways, and measures the difference:

- **Kubernetes:** one pod for each agent, always on.
- **Agent Substrate** v1.1.0: many agents take turns on a few worker pods. An idle agent is saved with its memory and wakes at the next question.

Both use the same image, limits (1 CPU, 512 MiB), questions and cluster. `agent_ui` and `search_evals` are not changed.

## Steps

`./deploy.sh` lists them all.

```bash
cd ~/united/deploy
cp config.env.example config.env        # fill in PROJECT_ID
./deploy.sh local                       # free: tests the image on this Mac, in Docker
./deploy.sh check
./deploy.sh cluster                     # COSTS MONEY from here on
./deploy.sh image                       # uploads about 1 GB
./deploy.sh k8s
./deploy.sh open-k8s                    # http://localhost:8541
./deploy.sh monitor
```

The comparison needs a clean start, because it also measures the deployment:

```bash
./deploy.sh remove k8s
./deploy.sh compare k8s
./deploy.sh remove k8s                  # the two nodes don't have room for both
./deploy.sh install-substrate           # Google's installer, asks a few questions
./deploy.sh compare substrate
./deploy.sh compare show
./deploy.sh destroy                     # ends the costs
```

The cluster has 2 `c3-standard-4` nodes for the agents and 2 `e2-standard-4` nodes for Substrate's own parts. They cost money day and night, used or not.

## What the comparison measures

20 agents, 4 users active at once, 5 workers. Change it with `--agents`, `--active` and `--workers`.

| Measured | Why |
|---|---|
| Time to deploy | Includes loading the image the first time, so it changes from run to run |
| First question, next questions, first question after a break | On Substrate, the first and the one after a break include waking up |
| Conversation remembered | It is only in memory. A pod that restarts loses it |
| CPU and memory reserved while everybody is away | This fills nodes, and nodes are what you pay for |
| What Substrate itself needs | Fixed, so it only pays off with enough idle agents |

Not equal: Substrate puts every agent in a gVisor sandbox. The plain pods have no sandbox.

Substrate doesn't put idle agents to sleep by itself. The comparison does it after each user; in real use, your front end has to call `suspend`.

## Monitoring

| Question | Where |
|---|---|
| Is it fast, does it fail, what does it hold? | Dashboard "United agent: Kubernetes and Substrate" in Cloud Monitoring |
| Who talks to whom right now? | `./deploy.sh network` |
| What was blocked? | `./deploy.sh network --verdict DROPPED`, and the dashboard's "refused" chart |
| How much traffic? | Dashboard: network received and sent |
| Why did it fail? | `./deploy.sh logs` |
| What is one Substrate agent doing? | `./deploy.sh ate logs actor <name> -a united -f` |
| Which agents sleep? | `./deploy.sh ate get actors -a united` |

- Alerts: more than 5% errors, chat slower than 3 seconds, restarting containers. They show in the console. For mail, add a notification channel to each alert there.
- `monitor` may skip alerts until their metric has data. Run it again after the first questions.
- Google's installer adds three more dashboards about Substrate itself.
- Each request writes one log line with its route, status and time. Questions and answers are never logged.

## A real model from Colab, for tests

`model/colab_cell.py` runs vLLM with Qwen3.5 4B on a Colab L4 and opens it through Cloudflare, with a key.

1. `pbcopy < model/colab_cell.py`, paste it into a Colab cell with an L4, and run it.
2. Paste its two `export` lines into a terminal, then in the same terminal:

```bash
./deploy.sh model                       # after ./deploy.sh image
./deploy.sh k8s                         # or: substrate, then open-substrate alice
```

3. Choose "Model on our GPU" in the chat. Any model works: the cell takes the one that vLLM is already running, or starts Qwen3.5 4B.

```
agent -> relay in the cluster (holds the address and the key) -> Cloudflare -> door in Colab (checks the key) -> vLLM
```

After Colab restarts, the address is new: run the cell and `./deploy.sh model` again. The agents stay as they are. Cloudflare means these tunnels for tests only. For real use, run vLLM on an L4 node in the cluster. Substrate can't give a GPU to an agent.

## Network

- **Not on the internet.** There is no login in the app, so it is only reached through `open-k8s` or `open-substrate`. Put a login in front before you change that.
- **Kubernetes:** only the test client and Google's metrics collector may connect. The agent only reaches the model's relay and DNS.
- **Substrate:** only through its router, with a certificate. Each agent needs its own egress policy to reach the model. `open-substrate` makes it.

## Good to know

- **Needs local data:** the search index is not in the repository. Build it with `bin/py search_evals/build.py`, which needs the provider databases.
- **PDF pages** are not in the image (2 GB), so the page viewer says so. `WITH_PDFS=1` in `config.env` adds them.
- **New provider data** or code: run `image` again, then `k8s` or `substrate`. Agents that already exist on Substrate keep their old version.
- **"Measure"** on the hill climbing page is off in the cluster.
- **Zone:** `us-central1-a` has the C3 machines that Substrate needs, and L4 GPUs. `us-west1-c` has no L4.
- **Other clusters are safe:** the script uses its own kubeconfig in `.work/`.
