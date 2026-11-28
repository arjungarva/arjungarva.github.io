---
title: "Running ANSYS Fluent on an HPC Cluster"
subtitle: "From clicking “Calculate” on a workstation to submitting a 192-core job before lunch — a practical, no-GUI guide for SLURM and PBS clusters."
date: "29 November 2026"
slug: running-ansys-fluent-on-hpc
---

Sooner or later every CFD user hits the wall. The mesh grows past a few million cells, a transient run needs weeks on a workstation, and someone says: “Just run it on the cluster.” Then you log in and find a black terminal, no Fluent window, and a scheduler that wants a script you have never written.

This guide closes that gap. The first half gets a first-time user from a case file to a running job. The second half is for people who already submit jobs and want them faster and more robust: scaling tests, core counts, checkpoints and the errors that waste a week.

By the end you will have three reusable pieces:

1. A **journal file** that runs Fluent with no GUI.
2. A **job script** for SLURM or PBS that launches Fluent in parallel.
3. A **scaling test** that tells you how many cores your case actually deserves.

![The whole workflow in six steps](images/fig01-workflow.png)
*Figure 1. The end-to-end workflow: set up on the workstation, solve on the cluster, analyse back home.*

## How a cluster thinks (and why there is no GUI)

A cluster is not one big computer. It is a small front door attached to a large back room, and you never walk into the back room yourself.

- **Login node** — where you land after `ssh`. You edit files, compile, and submit jobs here. You never run a solver here; admins kill heavy processes on login nodes, and fellow users will not thank you.
- **Scheduler** (SLURM or PBS) — the gatekeeper. You hand it a job script saying “I need 2 nodes, 48 cores each, for 24 hours.” It queues the request and starts your job when the hardware is free.
- **Compute nodes** — where Fluent actually runs, spread across many machines that talk over a fast interconnect such as InfiniBand.
- **Shared file system** — your home and scratch directories, visible from every node, so the case file you upload is the one every Fluent process reads.

![How a cluster is organised](images/fig02-cluster-layout.png)
*Figure 2. Login node, scheduler, compute nodes and shared storage.*

You touch only the login node; the scheduler starts Fluent on compute nodes, which all read the same files from shared storage.

The key mindset shift: the job starts when the scheduler decides, possibly at 3 a.m., with nobody watching. So everything you would normally click in the GUI must be written down in advance. That written-down script is the **journal file**, and it is the heart of this whole workflow.

## Your toolkit: logging in, editing and moving files

You need three kinds of tool on your own computer: a **terminal** to log in and run commands, an **editor** for journals and scripts, and a **file manager** to move cases and results. All three talk to the cluster over SSH, so one login works for all of them.

![Three tools, one connection](images/fig03-toolkit.png)
*Figure 3. Terminal, editor and file manager all reach the cluster through the same SSH login.*

### Recommended combinations

| Your computer | Log in (terminal) | Edit files | Move files and folders |
| --- | --- | --- | --- |
| Windows, all-in-one | MobaXterm | MobaXterm’s built-in editor, or VS Code Remote-SSH | MobaXterm’s SFTP side panel (drag and drop) |
| Windows, modern setup | Windows Terminal with the built-in OpenSSH client | VS Code with the Remote-SSH extension | WinSCP for browsing; `rsync` from WSL for big transfers |
| Windows, classic | PuTTY | WinSCP’s editor, or Notepad++ via WinSCP | WinSCP or FileZilla (SFTP) |
| macOS | Terminal or iTerm2 | VS Code Remote-SSH | `rsync`/`scp` in Terminal; Cyberduck or FileZilla for a GUI |
| Linux | Any terminal | VS Code Remote-SSH, or `vim`/`nano` on the cluster | `rsync`, or mount the cluster with `sshfs` |

<!--table:table-software-combinations.png-->

If you only adopt one thing from this table, make it **VS Code with Remote-SSH**: you get a file tree, an editor with syntax highlighting and a terminal, all on the cluster, in one window.

### Logging in

- Every modern operating system ships an SSH client: `ssh username@cluster.address` in a terminal is all you need. Windows 10 and 11 include OpenSSH, so PuTTY is optional now.
- **MobaXterm** (Windows) bundles a terminal, an SFTP browser and an X server, which makes it the easiest start if you also want X11 forwarding for the occasional GUI.
- Off campus, many clusters require a VPN or a jump host first. SSH handles jump hosts in one step with `ssh -J user@gateway user@cluster`.

### Editing files

- **VS Code Remote-SSH** opens folders on the cluster as if they were local. It runs a small server process on the login node; a few clusters restrict this, so check your site’s policy.
- **On the cluster itself**, `nano` is the gentlest editor for quick fixes (Ctrl+O saves, Ctrl+X exits). Learning a handful of `vim` commands pays off, because it is installed everywhere.
- **Editing on Windows and uploading** works, but watch the line endings (see the tricks section): a script saved with Windows line endings fails in confusing ways.

### Managing files and folders

- **GUI browsers** (WinSCP, FileZilla, Cyberduck, MobaXterm’s panel) are best for browsing, renaming and grabbing a few result files.
- **`rsync`** is best for anything large or repeated: it resumes interrupted transfers and only copies what changed.

```bash
# upload a case folder
rsync -avP tank_case/ user@cluster:/scratch/user/tank_case/

# bring back only results, skipping autosaves
rsync -avP --exclude 'autosave/' user@cluster:/scratch/user/tank_case/results/ ./results/
```

- **Many small files** (report outputs, image sequences) transfer far faster as one archive: `tar czf results.tar.gz results/` on the cluster, then copy the single file.
- **A tidy folder layout** saves you later. One folder per case, with the same subfolders every time:

```
/scratch/user/tank_case/
├── case.cas.h5
├── run.jou  restart.jou
├── job.sh   restart_job.sh
├── autosave/   # intermediate data, safe to prune
├── results/    # final case, data, report files, images
└── logs/       # scheduler and Fluent logs
```

## Before you submit anything

Five minutes of preparation here saves hours of failed jobs later.

**1. Set up the case on your workstation.** Mesh, models, boundary conditions, solver settings and report definitions are easiest in the GUI. Run a handful of iterations locally to confirm nothing diverges immediately, then save as `case.cas.h5`. The HDF5 (`.h5`) format, the default in recent Fluent releases, reads and writes much faster in parallel than the legacy `.cas`/`.dat` format.

**2. Move files to the cluster.** Use `rsync` rather than `scp`; it resumes broken transfers and skips unchanged files:

```bash
rsync -avP case.cas.h5 run.jou user@cluster:/scratch/user/tank_case/
```

Run from **scratch**, not home. Scratch is built for heavy parallel I/O; home is usually small, backed up and slow.

**3. Find the Fluent module.** Most clusters use environment modules:

```bash
module avail ansys         # list installed versions
module load ansys/2024R2   # the name differs per cluster
which fluent               # confirm it is on your PATH
```

**4. Check the licence.** Fluent checks out a licence from a server at start-up, and parallel runs also draw HPC licences per core. Ask your admin which licence server the compute nodes use and how many cores your licence allows. The server is usually set through an environment variable such as `ANSYSLMD_LICENSE_FILE=port@licserver`. A job that queues for a day and then dies on a licence error is the most avoidable failure there is.

**5. Know your cluster.** Note the cores per node, the partition or queue names, the maximum wall time and whether a short debug queue exists. These numbers go straight into your job script.

## Batch mode: talking to Fluent without a GUI

Every button in the Fluent GUI has a text equivalent in the **Text User Interface (TUI)**. A journal file is simply a list of TUI commands, executed top to bottom. Lines starting with `;` are comments.

Here is a steady-state journal you can adapt:

```scheme
; run.jou — steady-state run

; read the case prepared on the workstation
/file/read-case case.cas.h5

; never stop to ask "overwrite existing file?"
/file/confirm-overwrite? no

; save progress regularly so a crash or wall-time kill costs little
/file/auto-save/data-frequency 500
/file/auto-save/case-frequency if-case-is-modified
/file/auto-save/root-name autosave/tank

; initialise and solve
/solve/initialize/hyb-initialization
/solve/iterate 5000

; write final results and quit cleanly
/file/write-case-data results/tank_final.cas.h5
/exit yes
```

![Anatomy of a journal file](images/fig04-journal-anatomy.png)
*Figure 4. The five blocks of a journal file and what each replaces in the GUI.*

For a transient case, replace the solve block with a time-step size and a dual-time iteration (number of time steps, then maximum iterations per step):

```scheme
/solve/set/time-step 1e-4
/solve/dual-time-iterate 20000 20
```

Three habits make journals reliable:

- **Discover commands interactively.** Start Fluent in text mode (`fluent 3ddp -g`) on a small test, type a menu name such as `/solve/` and press Enter to list its options. Exact command names occasionally shift between releases, so test on the version installed on your cluster.
- **Answer every question in the journal.** Batch Fluent cannot pause for a yes/no prompt. If a command asks for confirmation, the answer must be on the next line or the run stalls.
- **Create the output folders first** (`mkdir -p autosave results`). Fluent will not create them for you.

## The job script: SLURM

The job script does two jobs: it asks the scheduler for resources (the `#SBATCH` lines), then launches Fluent on whatever nodes it was given.

```bash
#!/bin/bash
#SBATCH --job-name=tank_steady
#SBATCH --nodes=2                 # number of compute nodes
#SBATCH --ntasks-per-node=48      # MPI processes per node = cores per node
#SBATCH --time=24:00:00           # wall time (hh:mm:ss)
#SBATCH --partition=standard      # queue name on your cluster
#SBATCH --output=slurm_%j.out     # %j = job ID
#SBATCH --error=slurm_%j.err

module purge
module load ansys/2024R2

cd "$SLURM_SUBMIT_DIR"
mkdir -p autosave results

# one line per MPI task, so Fluent knows exactly where to place processes
srun hostname -s | sort > hosts_${SLURM_JOB_ID}.txt

fluent 3ddp -g \
  -t${SLURM_NTASKS} \
  -cnf=hosts_${SLURM_JOB_ID}.txt \
  -mpi=intel -ssh \
  -i run.jou > fluent_${SLURM_JOB_ID}.log 2>&1
```

![Anatomy of a SLURM job script](images/fig05-jobscript-anatomy.png)
*Figure 5. Every job script has the same three parts.*

What each Fluent flag does:

| Flag | Meaning |
| --- | --- |
| `3ddp` | 3D, double precision. Use `3d` for single precision, `2ddp` for 2D. Double precision is the safe default for cryogenic and other large-gradient problems. |
| `-g` | No GUI and no graphics window. |
| `-t48` | Number of parallel solver processes. Taking it from `$SLURM_NTASKS` keeps it in sync with what you requested. |
| `-cnf=file` | Host file listing the nodes to run on. |
| `-mpi=intel` | MPI library. Intel MPI and Open MPI ship with Fluent; your admin will know which works best on the interconnect. |
| `-ssh` | Use ssh instead of rsh to start processes on other nodes. |
| `-i run.jou` | Journal file to execute. |

<!--table:table-fluent-flags.png-->

Run `fluent -help` on your cluster for the full list; some sites also need an interconnect flag or a site-specific wrapper script.

## The job script: PBS Pro / Torque

The same job on a PBS cluster. The logic is identical; only the directives and variable names change. PBS hands you a ready-made host file in `$PBS_NODEFILE`, with one line per requested MPI process.

```bash
#!/bin/bash
#PBS -N tank_steady
#PBS -l select=2:ncpus=48:mpiprocs=48   # 2 nodes x 48 cores (PBS Pro syntax)
#PBS -l walltime=24:00:00
#PBS -q workq                           # queue name on your cluster
#PBS -j oe                              # merge stdout and stderr

cd "$PBS_O_WORKDIR"
module purge
module load ansys/2024R2
mkdir -p autosave results

NPROCS=$(wc -l < "$PBS_NODEFILE")

fluent 3ddp -g \
  -t${NPROCS} \
  -cnf="$PBS_NODEFILE" \
  -mpi=intel -ssh \
  -i run.jou > fluent_run.log 2>&1
```

On older Torque clusters the resource line is usually `#PBS -l nodes=2:ppn=48` instead of `select`.

If you move between clusters, this table is the whole translation:

| Task | SLURM | PBS |
| --- | --- | --- |
| Submit a job | `sbatch job.sh` | `qsub job.sh` |
| Your jobs in the queue | `squeue -u $USER` | `qstat -u $USER` |
| Job details | `scontrol show job <id>` | `qstat -f <id>` |
| Cancel a job | `scancel <id>` | `qdel <id>` |
| Interactive session | `salloc` or `srun --pty bash` | `qsub -I` |
| Nodes and cores | `--nodes`, `--ntasks-per-node` | `-l select=N:ncpus=C:mpiprocs=C` |
| Wall time | `--time=24:00:00` | `-l walltime=24:00:00` |
| Queue | `--partition=name` | `-q name` |
| Submit directory | `$SLURM_SUBMIT_DIR` | `$PBS_O_WORKDIR` |
| Job ID | `$SLURM_JOB_ID` | `$PBS_JOBID` |
| Host list | build from `srun hostname` | `$PBS_NODEFILE` |

<!--table:table-slurm-vs-pbs.png-->

## Submitting and watching your job

Submit with `sbatch job.sh` (or `qsub job.sh`) and note the job ID it prints. From then on, three commands cover most of your monitoring:

```bash
squeue -u $USER                  # PD = pending, R = running
tail -f fluent_123456.log        # live solver output, Ctrl+C to stop watching
grep -i error fluent_123456.log  # quick health check
```

![The life of a job](images/fig06-job-lifecycle.png)
*Figure 6. Job states as squeue and qstat report them, and what to check at each end state.*

The Fluent log is the same text you would see in the GUI console: residuals, report values, warnings. Report definitions written to `.out` files during the run are worth setting up on the workstation, because you can copy and plot them locally while the job is still going.

Two tips for the first job:

1. **Do a smoke test.** Set the journal to 10 iterations, request one node for 15 minutes on the debug queue if one exists, and confirm the whole chain works: module, licence, case read, solve, write. Only then submit the 24-hour job.
2. **Keep your terminal alive.** Long monitoring sessions on the login node survive dropped Wi-Fi if you run them inside `tmux` or `screen`. The job itself does not need your terminal; it keeps running after you log out.

## Restarting and chaining long runs

A run that needs 72 hours on a cluster with a 24-hour wall-time limit is normal, not a problem. You split it into a chain of jobs, each starting from the data file the previous one wrote.

**A restart journal** reads the original case plus the most recent data file, then carries on. Rather than editing the file name by hand every time, let the job script find the newest autosave and write the journal for you:

```bash
# inside the job script, before the fluent command
LATEST=$(ls -t autosave/*.dat.h5 | head -1)

cat > restart.jou <<EOF
/file/read-case case.cas.h5
/file/read-data ${LATEST}
/file/confirm-overwrite? no
/file/auto-save/data-frequency 500
/file/auto-save/root-name autosave/tank
/solve/iterate 5000
/file/write-case-data results/tank_restart.cas.h5
/exit yes
EOF
```

Note there is no initialisation command: initialising would throw away the solution you just read. For a transient case, Fluent continues from the flow time stored in the data file, so `/solve/dual-time-iterate` simply adds more time steps.

If the case itself changed during the run (for example, an adapted mesh), make sure the autosave writes case files too and read the matching pair.

**Chain the jobs** so the scheduler starts each one only after the previous one ends, without you being awake:

```bash
# SLURM
jid1=$(sbatch --parsable job.sh)
jid2=$(sbatch --parsable --dependency=afterany:${jid1} restart_job.sh)
sbatch --dependency=afterany:${jid2} restart_job.sh

# PBS
jid1=$(qsub job.sh)
qsub -W depend=afterany:${jid1} restart_job.sh
```

![Chained jobs past the wall-time limit](images/fig07-chained-jobs.png)
*Figure 7. A chain of three jobs, each restarting from the previous one’s autosave.*

Use `afterany` rather than `afterok` when jobs are expected to hit the wall-time limit: a job killed at its limit does not count as “OK”, so an `afterok` chain would stop after the first link. The trade-off is that a genuinely crashed job also triggers the next one, so check the log between links on important runs.

## Running many cases: job arrays and parameter sweeps

A mesh-independence study, a sweep of inlet velocities or a set of fill levels is the same workflow repeated. Instead of five job scripts, submit one **job array**: the scheduler runs the same script several times and gives each copy its own index.

The most robust pattern is one case file per design point, prepared on the workstation: `case_1.cas.h5`, `case_2.cas.h5` and so on. A journal template with a placeholder is filled in per index:

```scheme
; sweep_template.jou
/file/read-case case_IDX.cas.h5
/file/confirm-overwrite? no
/solve/initialize/hyb-initialization
/solve/iterate 3000
/file/write-case-data results/case_IDX_final.cas.h5
/exit yes
```

```bash
#!/bin/bash
#SBATCH --job-name=sweep
#SBATCH --array=1-5               # five design points
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=48
#SBATCH --time=12:00:00
#SBATCH --output=sweep_%A_%a.out  # %A = array ID, %a = index

module load ansys/2024R2
cd "$SLURM_SUBMIT_DIR"
mkdir -p results

IDX=${SLURM_ARRAY_TASK_ID}
sed "s/IDX/${IDX}/g" sweep_template.jou > sweep_${IDX}.jou
srun hostname -s | sort > hosts_${SLURM_JOB_ID}.txt

fluent 3ddp -g -t${SLURM_NTASKS} -cnf=hosts_${SLURM_JOB_ID}.txt \
  -mpi=intel -ssh -i sweep_${IDX}.jou > fluent_case_${IDX}.log 2>&1
```

On PBS Pro, the equivalents are `#PBS -J 1-5` and `$PBS_ARRAY_INDEX` (older Torque uses `-t 1-5` and `$PBS_ARRAYID`).

Two cautions. Every array member checks out its own licences at the same time, so five 48-core cases need five times the HPC licences of one. And if you prefer a single case with Fluent input parameters, the TUI commands to edit them prompt interactively and differ between releases; record the exact prompt sequence on your version before scripting it.

## How many cores does your case deserve?

More cores is not always faster. Each Fluent process owns a chunk of the mesh, and at every iteration neighbouring chunks exchange data across partition boundaries. Split the mesh too finely and processes spend more time talking than computing.

![How Fluent splits the work](images/fig08-domain-decomposition.png)
*Figure 8. Domain decomposition: each process owns a partition and exchanges boundary values every iteration.*

**Start with cells per core.** A widely used rule of thumb is roughly 50,000–100,000 cells per core for good parallel efficiency, with returns dropping off sharply somewhere below about 20,000. A 10-million-cell mesh therefore starts sensibly at 100–200 cores. Treat this as a starting point, not a law; physics models, interconnect and hardware all shift it.

**Then measure, with a scaling test.** It costs a few node-hours and tells you the truth for your case on your cluster:

1. Take your real case, already initialised and run for a few hundred iterations so the flow is developed.
2. Run a fixed 100 iterations at 1, 2, 4 and 8 nodes. Wrap the iterations with Fluent’s timers so the log reports time per iteration:

    ```scheme
    /parallel/timer/reset
    /solve/iterate 100
    /parallel/timer/usage
    ```

3. Compute speed-up and efficiency against the smallest run, with T~1~ its wall time per iteration on N~1~ cores:

    $$S(N) = \frac{T_1}{T_N}, \qquad E(N) = \frac{S(N)\,N_1}{N}$$

    <!--formula:formula-speedup-efficiency.png-->

4. Pick the largest core count where efficiency stays above about 70%. Beyond that you are burning allocation for little gain, and larger jobs often wait longer in the queue anyway.

![Why more cores is not always faster](images/fig09-scaling-behaviour.png)
*Figure 9. The typical shape of a strong-scaling curve (illustrative). Your own test tells you where the zones fall.*

A blank table to fill in for your own case:

| Nodes | Cores | Cells per core | Wall time per iteration (s) | Speed-up | Efficiency |
| --- | --- | --- | --- | --- | --- |
| 1 |  |  |  | 1.00 | 100% |
| 2 |  |  |  |  |  |
| 4 |  |  |  |  |  |
| 8 |  |  |  |  |  |

<!--table:table-scaling-template.png-->

**Other levers worth knowing:**

- **Fill whole nodes.** Request all cores on each node rather than scattering processes, so most communication stays inside a node.
- **Use the fast interconnect.** If the run is unexpectedly slow across nodes, MPI may have fallen back to Ethernet. Ask your admin which MPI and flags use InfiniBand on your system.
- **Watch I/O.** Writing a large data file every 50 iterations can cost more than the solve. Save less often, write to scratch, and use the `.h5` format.
- **Partitioning.** Fluent partitions the mesh automatically when it reads the case in parallel; the default (METIS-based) is usually good. Check the partition report in the log if one process seems to lag.

## When you really need the GUI on the cluster

Batch mode should be your default, but sometimes you need to see the case: a mesh too large to open on your workstation, or a setup step that is painful in the TUI. There are three common routes, from best to worst experience:

1. **A remote desktop on a visualisation node.** Many clusters offer a web portal (such as Open OnDemand) or a VNC service that gives you a full Linux desktop on a node with a GPU. Fluent opens there just as it does on a workstation. Ask your admin whether this exists before trying anything else.
2. **An interactive job with X11 forwarding.** Request compute resources interactively, then start Fluent with graphics:

    ```bash
    ssh -X user@cluster
    salloc --nodes=1 --ntasks=16 --time=02:00:00 --x11   # SLURM
    # or: qsub -I -X -l select=1:ncpus=16 -l walltime=02:00:00   (PBS)
    fluent 3ddp -t16
    ```

    X11 sends every frame over the network, so it is workable on campus and painful from home. Use it for setup, not for watching a solve.

3. **The Fluent Launcher’s scheduler option.** Recent releases can submit a parallel session to SLURM or PBS directly from the launcher. Availability depends on how Fluent was installed on your cluster, so check with your admin.

Whatever route you use, interactive sessions consume your allocation while you think, so close them when you are done.

## Post-processing without a screen

The cheapest post-processing happens during the solve. Anything you can define on the workstation before submitting will be written by the batch run with no extra effort.

- **Report definitions and report files.** Set up the monitors you care about (outlet temperature, wall heat flux, pressure drop, mass imbalance) and tick “write to file”. Fluent appends a line per iteration or time step to a `.out` text file, which you can plot in Python or MATLAB while the job is still running.
- **Automatic exports.** For transient runs, Calculation Activities can export solution data every N time steps for later post-processing in CFD-Post, ParaView or EnSight.
- **Images in batch.** Fluent can save contour and vector plots from a journal. The pattern is to set the picture format, display a graphics object you defined in the GUI and save it:

    ```scheme
    /display/set/picture/driver png
    /display/objects/display contour-temperature
    /display/save-picture results/temperature.png
    ```

    In pure `-g` mode there is no graphics window, so some releases need Fluent started with a graphics driver option (often `-gu -driver null`) for image saving to work. Test this on a tiny case first.

- **Scripting with Python.** Ansys also provides PyFluent, a Python interface that can launch Fluent, change settings and extract results. If you already live in Python, it is worth a look for sweeps and automated post-processing.

For anything exploratory (streamlines, iso-surfaces, picking the right view), copy the final case and data back with `rsync` and open them on your workstation or a remote desktop. Batch is for the repeatable parts.

## When things go wrong

Most failed Fluent jobs fall into a handful of patterns. Check the scheduler’s `.out`/`.err` files and the Fluent log, then match the symptom:

![Where did my job go wrong?](images/fig10-troubleshooting-tree.png)
*Figure 10. A quick decision tree for failed jobs. The table below adds the details.*

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Licence checkout failed at start-up | Compute nodes cannot reach the licence server, or all HPC licences are in use | Set the licence variable in the job script; ask your admin to confirm the server is reachable from compute nodes |
| Job sits at “starting processes”, then times out | Passwordless ssh between nodes not set up, or wrong MPI for the interconnect | Set up ssh keys inside the cluster; try the other bundled MPI; ask for the site’s recommended flags |
| Error about opening a display | Graphics requested in batch mode | Make sure `-g` is on the command line and the journal has no GUI-only commands |
| Run stops at a question | A command asked for confirmation | Add the answer on the next journal line; add `/file/confirm-overwrite? no` |
| Killed at the wall-time limit with nothing saved | No autosave, or the final write never happened | Autosave every few hundred iterations; size the iteration count to fit the wall time |
| Disk quota exceeded | Autosave writing too many large files | Save less often and cap the number kept with the auto-save options; work in scratch |
| Runs on fewer cores than requested | `-t` hard-coded and out of sync with the request | Take `-t` from `$SLURM_NTASKS` or the host-file line count |
| Diverges on the cluster but not locally | Usually physics or initialisation, not the cluster | Reproduce on a small core count; check that the same version and precision are used |

<!--table:table-troubleshooting.png-->

**Habits that prevent most of this:**

- **Plan for the wall time.** Size the iteration count so the job finishes and writes its results inside the limit, with margin. For long transient runs, chain jobs that each restart from the last data file.
- **Use Fluent’s checkpoint files.** A running Fluent session periodically looks for files named `check-fluent` (save now and continue) and `exit-fluent` (save and stop). By default it looks in `/tmp` on the node running the host process; check your release’s documentation for how to point it at your working directory.
- **Keep a log of every run.** Job ID, core count, mesh, settings changed, outcome. Three months later, at thesis-writing time, you will be grateful.
- **Post-process locally or interactively.** Copy final results back with `rsync`, or open them in an interactive session. Batch runs are for solving.

## Tricks that save hours

None of these are required, but together they turn the cluster from a chore into a routine.

### Connect with one word

An SSH config file on your own computer (`~/.ssh/config`, which on Windows is `C:\Users\you\.ssh\config`) gives the cluster a short name. VS Code, `rsync` and `scp` all read it too.

```
Host hpc
    HostName cluster.institute.ac.in
    User your_username
    IdentityFile ~/.ssh/id_ed25519
    ServerAliveInterval 60
    # ProxyJump user@gateway.institute.ac.in   # only if your site needs a jump host
```

Now `ssh hpc` logs you in, and `rsync -avP case/ hpc:/scratch/user/case/` just works. `ServerAliveInterval` stops idle sessions from dropping.

### Stop typing your password

Create a key pair once and copy the public half to the cluster:

```bash
ssh-keygen -t ed25519          # accept the defaults; set a passphrase
ssh-copy-id hpc                # macOS / Linux
```

On Windows, paste the contents of `id_ed25519.pub` into `~/.ssh/authorized_keys` on the cluster instead. Some sites require two-factor login regardless; follow their rules.

### Shortcuts on the cluster

Add these to `~/.bashrc` on the cluster, then run `source ~/.bashrc`:

```bash
alias sq='squeue -u $USER'
alias sqw='watch -n 60 squeue -u $USER'
alias scr='cd /scratch/$USER'
alias lastlog='ls -t fluent_*.log | head -1 | xargs tail -n 30'
```

### Survive dropped connections

Run long interactive work inside `tmux`. If Wi-Fi drops, log back in and reattach with everything as you left it:

```bash
tmux new -s fluent      # start a named session
# Ctrl+B then D          detach and leave it running
tmux attach -t fluent   # come back later
```

### Let the cluster tell you

Ask the scheduler to email you instead of checking all evening:

```bash
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=you@institute.ac.in
```

PBS uses `#PBS -m ae` and `#PBS -M you@institute.ac.in`.

### Check before you wait

- `sbatch --test-only job.sh` reports when SLURM expects the job to start, without submitting it.
- `sinfo` shows which partitions have idle nodes right now.
- After a job, `sacct -j <id> --format=JobID,Elapsed,MaxRSS,State` shows run time, memory and how it ended. Many sites also provide `seff <id>`, a one-screen efficiency summary.

### Keep your quota healthy

- `du -sh * | sort -h` lists folders by size, largest last. Autosave folders are usually the culprit.
- Your quota command depends on the file system: `quota -s` on many systems, `lfs quota -u $USER /scratch` on Lustre. Your cluster guide names the right one.
- Scratch is often **purged** after a set number of days without access. Copy final results somewhere permanent as soon as a run ends.

### Fix the Windows line-ending trap

Scripts saved on Windows end each line with CRLF, and bash then reports baffling errors such as `$'\r': command not found`. Convert once on the cluster with `dos2unix job.sh run.jou`, or set your editor to save with LF line endings (in VS Code, click “CRLF” in the status bar and choose “LF”).

### Small habits

- Use `rsync --dry-run` before any transfer that could overwrite results.
- Press Ctrl+R in the terminal to search your command history instead of retyping long commands.
- Keep your journals and job scripts in a Git repository. Then you know exactly which settings produced which result, which matters most at thesis-writing time.

## Wrapping up

Running Fluent on a cluster comes down to one idea: write down in advance everything you would have clicked. The journal says what Fluent should do, the job script says where and with how many cores, and the scaling test says how many cores are worth asking for. Once those three files exist, a new case is mostly a matter of copying them and changing a few names.

Pre-submission checklist:

- [ ] Case runs a few iterations on the workstation and is saved as `.cas.h5`
- [ ] Case, journal and job script are in a scratch directory on the cluster
- [ ] Output folders exist (`autosave`, `results`)
- [ ] Journal reads the case, sets autosave, solves, writes results and exits
- [ ] Every question in the journal has its answer on the next line
- [ ] Job script loads the right Fluent module and licence settings
- [ ] `-t` comes from the scheduler, not a hard-coded number
- [ ] Iteration count fits inside the wall time, with margin
- [ ] Smoke test passed on a short run
- [ ] Core count chosen from cells per core or a scaling test

*If this saved you a week of trial and error, share it with the next person in your lab who says “just run it on the cluster.”*

## Glossary

| Term | Meaning |
| --- | --- |
| Core | One processing unit; Fluent usually runs one solver process per core. |
| Node | One physical machine in the cluster, typically with dozens of cores. |
| Login node | The shared machine you `ssh` into to edit and submit; never for solving. |
| Compute node | A machine the scheduler assigns to your job, where Fluent runs. |
| Scheduler | Software (SLURM, PBS) that queues jobs and allocates nodes. |
| Partition / queue | A named group of nodes with its own limits, such as wall time. |
| Wall time | Real elapsed time a job may run before the scheduler stops it. |
| MPI | Message Passing Interface, the library Fluent processes use to exchange data. |
| Interconnect | The network linking nodes; InfiniBand is fast, Ethernet much slower. |
| Host file | A list of node names telling Fluent where to start its processes. |
| Partition (mesh) | The piece of the mesh owned by one Fluent process. |
| Journal file | A text file of Fluent TUI commands run in sequence. |
| TUI | Fluent’s Text User Interface, the command equivalent of the GUI. |
| Scratch | Fast, large, usually unbacked-up storage meant for running jobs. |
| Speed-up / efficiency | How much faster a run gets with more cores, and how well each added core is used. |

<!--table:table-glossary.png-->

## Further reading

- **Ansys Fluent User’s Guide and Text Command List** — in the Ansys Help portal (login required). The chapters on parallel processing, batch execution and the TUI are the authoritative reference for your release.
- [Slurm sbatch manual](https://slurm.schedmd.com/sbatch.html) — every `#SBATCH` option, including arrays and dependencies.
- [Advanced Slurm job submission (University of Sheffield)](https://docs.hpc.shef.ac.uk/en/latest/hpc/scheduler/advanced/advanced_job_submission_and_control.html) — a clear worked guide to job arrays and dependency chains.
- [PyFluent on GitHub](https://github.com/ansys/pyfluent) — the Python interface to Fluent; current releases support Fluent 2024 R2 and later.
- [Open OnDemand](https://github.com/OSC/ondemand) — the open-source web portal many HPC centres use for remote desktops and GUI applications.
- Your own cluster’s user guide — queue names, limits, module names and recommended MPI settings always live there.
