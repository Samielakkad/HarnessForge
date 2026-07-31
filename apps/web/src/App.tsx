import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Activity,
  ArrowRight,
  Ban,
  CircleCheckBig,
  CircleX,
  Download,
  ExternalLink,
  FileDiff,
  Filter,
  GitBranch,
  GitPullRequest,
  LockKeyhole,
  Play,
  Plus,
  RefreshCw,
  Save,
  ShieldCheck,
  Square,
} from 'lucide-react'
import { useEffect, useState, type SyntheticEvent } from 'react'
import { Link, Navigate, Route, Routes, useNavigate, useParams } from 'react-router-dom'

import {
  api,
  errorMessage,
  type Evaluation,
  type GitHubImport,
  type HarnessCreateRequest,
  type Run,
  type RunEvent,
} from './api/client'
import { PageHeader, Shell } from './components/Shell'
import { EmptyState, ErrorState, Status } from './components/Status'

const terminalStates = new Set(['completed', 'failed', 'timed_out', 'cancelled', 'policy_blocked'])

export function App() {
  return (
    <Shell>
      <Routes>
        <Route path="/" element={<Workspace />} />
        <Route path="/tasks" element={<TaskBuilder />} />
        <Route path="/harnesses" element={<HarnessEditor />} />
        <Route path="/runs/new" element={<NewEvaluation />} />
        <Route path="/runs/:runId" element={<RunDetail />} />
        <Route path="/compare" element={<Comparison />} />
        <Route path="/experiments" element={<Experiments />} />
        <Route path="/reports" element={<Reports />} />
        <Route path="/settings" element={<SettingsView />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Shell>
  )
}

function Workspace() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const health = useQuery({ queryKey: ['health'], queryFn: api.health, refetchInterval: 10_000 })
  const tasks = useQuery({ queryKey: ['tasks'], queryFn: api.tasks })
  const harnesses = useQuery({ queryKey: ['harnesses'], queryFn: api.harnesses })
  const runs = useQuery({ queryKey: ['runs'], queryFn: api.runs, refetchInterval: 2_000 })
  const demo = useMutation({
    mutationFn: api.runDemo,
    onSuccess: (result) => {
      void queryClient.invalidateQueries()
      if (result.run) void navigate(`/runs/${result.run.id}`)
    },
  })
  const failure = health.error ?? tasks.error ?? harnesses.error ?? runs.error
  return (
    <>
      <PageHeader
        title="Home"
        subtitle="Run repeatable coding tasks, inspect the agent's work, and decide whether the result is trustworthy."
      />
      {failure && <ErrorState error={errorMessage(failure)} />}
      <section className="home-command" aria-labelledby="home-command-title">
        <div className="command-copy">
          <h2 id="home-command-title">Run a coding agent evaluation</h2>
          <p>Give the agent a saved task. HarnessForge runs it in isolation, checks the tests, and records every action.</p>
          <div className="button-row">
            <Link className="button" to="/runs/new"><Plus size={16} />New evaluation</Link>
            <button className="button secondary" onClick={() => demo.mutate()} disabled={demo.isPending}><Play size={16} />{demo.isPending ? 'Starting sample...' : 'Try the sample'}</button>
          </div>
        </div>
        <ol className="command-steps">
          <li><b>1</b><span><strong>Choose a task</strong><small>What should the agent fix?</small></span></li>
          <li><b>2</b><span><strong>Choose its behavior</strong><small>How should it plan and verify?</small></span></li>
          <li><b>3</b><span><strong>Review the result</strong><small>See checks, code, and activity.</small></span></li>
        </ol>
        <div className="command-runtime">
          {health.data ? <span className="runtime-state"><i className={health.data.status === 'ok' ? 'runtime-indicator ok' : 'runtime-indicator'} /><strong>{health.data.status === 'ok' ? 'Ready to run' : 'Ready with limits'}</strong></span> : <span>Checking runtime...</span>}
          <span><LockKeyhole size={15} />Tests run without internet access</span>
          <Link to="/settings">System details</Link>
        </div>
      </section>
      <section className="overview-stats" aria-label="Workspace summary">
        <Metric label="All evaluations" value={runs.data?.length ?? 0} />
        <Metric label="Passed" value={runs.data?.filter((run) => run.state === 'completed').length ?? 0} />
        <Metric label="Coding tasks" value={tasks.data?.length ?? 0} />
        <Metric label="Agent behaviors" value={harnesses.data?.length ?? 0} />
      </section>
      <section className="panel results-panel">
        <PanelTitle title="Recent results" action={<div className="panel-actions"><Link to="/reports">View all</Link><button className="icon-button" aria-label="Refresh results" title="Refresh results" onClick={() => void runs.refetch()}><RefreshCw size={16} /></button></div>} />
        {runs.data?.length ? <RunTable runs={runs.data} /> : <EmptyState title="No evaluations yet" detail="Run the sample or create an evaluation to see results here." />}
      </section>
    </>
  )
}

function NewEvaluation() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const tasks = useQuery({ queryKey: ['tasks'], queryFn: api.tasks })
  const harnesses = useQuery({ queryKey: ['harnesses'], queryFn: api.harnesses })
  const [taskKey, setTaskKey] = useState('')
  const [harnessId, setHarnessId] = useState('')
  const selectedTask = tasks.data?.find((task) => task.key === taskKey)
  const selectedHarness = harnesses.data?.find((harness) => harness.id === harnessId)
  const create = useMutation({
    mutationFn: async () => {
      const run = await api.createRun(taskKey, harnessId)
      return api.executeRun(run.id)
    },
    onSuccess: (run) => {
      void queryClient.invalidateQueries({ queryKey: ['runs'] })
      void navigate(`/runs/${run.id}`)
    },
  })
  const ready = Boolean(taskKey && harnessId)
  return <>
    <PageHeader title="Start a new evaluation" subtitle="Choose what the agent should work on and how it should behave. We will run it and show you the result." />
    <div className="evaluation-progress" aria-label="Evaluation setup progress"><span className="active"><b>1</b>Set up</span><span><b>2</b>Agent runs</span><span><b>3</b>See result</span></div>
    <div className="new-evaluation-layout">
      <form className="panel evaluation-form" onSubmit={(event) => { event.preventDefault(); create.mutate() }}>
        <div className="form-section-heading"><span>01</span><div><h2>What should the agent work on?</h2><p>Pick a saved coding task. Each task includes the code and tests.</p></div></div>
        <label>Coding task<select required value={taskKey} onChange={(event) => setTaskKey(event.target.value)}><option value="">Choose a coding task</option>{tasks.data?.map((task) => <option key={task.key} value={task.key}>{task.title}</option>)}</select></label>
        {!tasks.isLoading && !tasks.data?.length && <div className="inline-empty"><span>No tasks saved yet.</span><Link to="/tasks">Add a GitHub task</Link></div>}
        <div className="form-divider" />
        <div className="form-section-heading"><span>02</span><div><h2>How should the agent work?</h2><p>Choose its rules, tools, and whether it must check its work.</p></div></div>
        <label>Agent behavior<select required value={harnessId} onChange={(event) => setHarnessId(event.target.value)}><option value="">Choose agent behavior</option>{harnesses.data?.map((harness) => <option key={`${harness.id}:${harness.version}`} value={harness.id}>{harness.name} - version {harness.version}</option>)}</select></label>
        {!harnesses.isLoading && !harnesses.data?.length && <div className="inline-empty"><span>No agent behavior saved yet.</span><Link to="/harnesses">Create one</Link></div>}
        {create.error && <ErrorState error={errorMessage(create.error)} />}
        <section className={selectedTask && selectedHarness ? 'evaluation-confirmation ready' : 'evaluation-confirmation'} aria-live="polite">
          <div className="confirmation-copy"><CircleCheckBig size={20} /><div><strong>{selectedTask && selectedHarness ? 'Ready to evaluate' : 'Choose both options to continue'}</strong><span>{selectedTask && selectedHarness ? `${selectedTask.title} will run with ${selectedHarness.name}.` : 'Select a coding task and an agent behavior above.'}</span></div></div>
          <div className="confirmation-output"><span><ShieldCheck size={15} />Test result</span><span><FileDiff size={15} />Code changes</span><span><Activity size={15} />Agent activity</span></div>
          <details className="technical-details"><summary>Technical details</summary><dl><div><dt>Task version</dt><dd>{selectedTask?.revision.slice(0, 10) ?? 'Not selected'}</dd></div><div><dt>Behavior ID</dt><dd>{selectedHarness ? `${selectedHarness.id} / v${selectedHarness.version}` : 'Not selected'}</dd></div><div><dt>Execution</dt><dd>Isolated local runtime</dd></div></dl></details>
        </section>
        <div className="evaluation-form-actions"><Link className="button secondary" to="/">Cancel</Link><button className="button" disabled={!ready || create.isPending}><Play size={16} />{create.isPending ? 'Starting evaluation...' : 'Start evaluation'}</button></div>
      </form>
    </div>
  </>
}

function TaskBuilder() {
  const queryClient = useQueryClient()
  const [url, setUrl] = useState('')
  const [ref, setRef] = useState('')
  const [testCommand, setTestCommand] = useState('python -m pytest')
  const [timeout, setTimeoutValue] = useState(900)
  const [imported, setImported] = useState<GitHubImport | null>(null)
  const importer = useMutation({
    mutationFn: () => api.importGitHub({
      url,
      ref: ref || null,
      image: 'harnessforge-runner:local',
      test_command: testCommand,
      timeout_seconds: timeout,
      cpu_limit: 2,
      memory_mb: 4096,
      pid_limit: 256,
      disk_mb: 4096,
      output_limit_bytes: 5_000_000,
      writable_paths: ['src', 'tests'],
      forbidden_paths: ['.github', '.git'],
      required_tests: ['declared-tests'],
    }),
    onSuccess: setImported,
  })
  const persist = useMutation({
    mutationFn: () => api.createTask(imported?.manifest ?? {}),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['tasks'] }),
  })
  const submit = (event: SyntheticEvent<HTMLFormElement>) => { event.preventDefault(); importer.mutate() }
  return (
    <>
      <PageHeader title="Add a GitHub task" subtitle="Paste a repository, issue, or pull request link. We will prepare it as a repeatable coding test." />
      <div className="editor-layout">
        <form className="panel form-panel" onSubmit={submit}>
          <PanelTitle title="1. Paste a GitHub link" />
          <label>GitHub URL<input type="url" required placeholder="https://github.com/owner/repository/issues/123" value={url} onChange={(event) => setUrl(event.target.value)} /></label>
          <details className="advanced-settings"><summary>Advanced settings</summary><div><label>Branch, tag, or commit <span>optional</span><input placeholder="Leave blank to use the default branch" value={ref} onChange={(event) => setRef(event.target.value)} /></label><div className="field-row"><label>Test command<input required value={testCommand} onChange={(event) => setTestCommand(event.target.value)} /></label><label>Time limit (seconds)<input type="number" min={1} max={86400} value={timeout} onChange={(event) => setTimeoutValue(event.target.valueAsNumber)} /></label></div></div></details>
          <div className="trust-callout"><ShieldCheck size={18} /><div><strong>Your computer stays protected</strong><span>The coding task runs without internet access and never receives your GitHub token.</span></div></div>
          {importer.error && <ErrorState error={errorMessage(importer.error)} />}
          <button className="button" disabled={importer.isPending}><GitPullRequest size={16} />{importer.isPending ? 'Preparing task...' : 'Prepare task'}</button>
        </form>
        <section className="panel manifest-panel">
          <PanelTitle title="2. Check the task" action={imported && <Status value="ready" />} />
          {!imported ? <EmptyState title="Your task will appear here" detail="We will show the title and exact code version before you save it." /> : <>
            <div className="metadata-grid"><Data label="Repository" value={imported.snapshot.canonical_url} /><Data label="Base commit" value={imported.snapshot.base_commit} mono /><Data label="Default branch" value={imported.snapshot.default_branch} /><Data label="Retrieved" value={formatDate(imported.snapshot.retrieved_at)} /><Data label="Rate remaining" value={String(imported.rate_remaining ?? 'unknown')} /><Data label="Trust" value={imported.snapshot.source_provenance.trust ?? 'untrusted'} /></div>
            <div className="imported-copy"><h3>{imported.title}</h3><pre>{imported.body}</pre></div>
            <div className="button-row"><button className="button" onClick={() => persist.mutate()} disabled={persist.isPending}><Save size={16} />Save task</button><a className="button secondary" href={imported.source_url} target="_blank" rel="noreferrer"><ExternalLink size={16} />View on GitHub</a></div>
            {persist.isSuccess && <p className="success-note">Task revision saved. It is now available for run creation.</p>}
            {persist.error && <ErrorState error={errorMessage(persist.error)} />}
          </>}
        </section>
      </div>
    </>
  )
}

function HarnessEditor() {
  const queryClient = useQueryClient()
  const harnesses = useQuery({ queryKey: ['harnesses'], queryFn: api.harnesses })
  const [name, setName] = useState('Verification required')
  const [identifier, setIdentifier] = useState('verification-required-v1')
  const [verification, setVerification] = useState<'optional' | 'required'>('required')
  const create = useMutation({ mutationFn: () => api.createHarness(defaultHarness(identifier, name, verification)), onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['harnesses'] }) })
  return <>
    <PageHeader title="Agent behavior" subtitle="Control how the coding agent works and whether it must check its answer." />
    <div className="editor-layout">
      <form className="panel form-panel" onSubmit={(event) => { event.preventDefault(); create.mutate() }}>
        <PanelTitle title="Create a behavior" />
        <label>Behavior name<input value={name} onChange={(event) => setName(event.target.value)} /></label>
        <fieldset><legend>Must the agent run tests before finishing?</legend><div className="segmented"><button type="button" className={verification === 'optional' ? 'active' : ''} onClick={() => setVerification('optional')}>No, optional</button><button type="button" className={verification === 'required' ? 'active' : ''} onClick={() => setVerification('required')}>Yes, required</button></div></fieldset>
        <details className="advanced-settings"><summary>Advanced settings</summary><div><label>Behavior ID<input value={identifier} onChange={(event) => setIdentifier(event.target.value)} /></label><div className="metadata-grid"><Data label="Provider" value="deterministic-fake" /><Data label="Planning" value="single-pass" /><Data label="Tools" value="8 typed tools" /><Data label="Max steps" value="20" /></div></div></details>
        {create.error && <ErrorState error={errorMessage(create.error)} />}
        <button className="button"><Save size={16} />Save behavior</button>
      </form>
      <section className="panel"><PanelTitle title="Saved behaviors" />{harnesses.data?.length ? <div className="config-list">{harnesses.data.map((harness) => <div key={harness.id}><div><strong>{harness.name}</strong><code>{harness.id}</code></div><span>v{harness.version}</span></div>)}</div> : <EmptyState title="No saved behavior" detail="Try the sample or create your first behavior." />}</section>
    </div>
  </>
}

function RunDetail() {
  const { runId = '' } = useParams()
  const queryClient = useQueryClient()
  const [filter, setFilter] = useState('all')
  const run = useQuery({ queryKey: ['run', runId], queryFn: () => api.run(runId), refetchInterval: (query) => terminalStates.has(query.state.data?.state ?? '') ? false : 1_000 })
  const events = useQuery({ queryKey: ['events', runId], queryFn: () => api.events(runId), refetchInterval: terminalStates.has(run.data?.state ?? '') ? false : 1_000 })
  const evaluation = useQuery({ queryKey: ['evaluation', runId], queryFn: () => api.evaluation(runId), enabled: run.data?.state === 'completed', retry: false })
  const cancel = useMutation({ mutationFn: () => api.cancelRun(runId), onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['run', runId] }) })
  const prepare = useMutation({ mutationFn: () => api.prepareExport(runId) })
  useEffect(() => {
    if (!runId || terminalStates.has(run.data?.state ?? '')) return
    const source = new EventSource(`/api/runs/${runId}/events/stream`)
    source.onmessage = () => void queryClient.invalidateQueries({ queryKey: ['events', runId] })
    source.addEventListener('state', () => { void queryClient.invalidateQueries({ queryKey: ['run', runId] }); void queryClient.invalidateQueries({ queryKey: ['events', runId] }) })
    source.onerror = () => source.close()
    return () => source.close()
  }, [queryClient, run.data?.state, runId])
  if (run.isLoading) return <Loading />
  if (!run.data) return <ErrorState error={errorMessage(run.error)} />
  const artifactEvent = events.data?.find((event) => event.type === 'artifact')
  const artifactId = artifactEvent && typeof artifactEvent.payload.artifact_id === 'string' ? artifactEvent.payload.artifact_id : null
  const visibleEvents = (events.data ?? []).filter((event) => filter === 'all' || event.type === filter)
  return <>
    <PageHeader title="Evaluation result" subtitle={run.data.task_manifest_id} actions={<>{!terminalStates.has(run.data.state) && <button className="button danger" onClick={() => cancel.mutate()}><Square size={15} />Stop evaluation</button>}{run.data.state === 'completed' && <button className="button" onClick={() => prepare.mutate()}><GitBranch size={16} />Prepare code contribution</button>}</>} />
    {evaluation.data ? <section className={evaluation.data.passed ? 'outcome-banner outcome-pass' : 'outcome-banner outcome-fail'}>{evaluation.data.passed ? <CircleCheckBig size={26} /> : <CircleX size={26} />}<div><strong>{evaluation.data.passed ? 'This evaluation passed' : 'This evaluation needs attention'}</strong><span>{evaluation.data.passed ? 'The agent finished the task and all required checks passed.' : 'One or more required checks did not pass. Review the checks below.'}</span></div><Status value={evaluation.data.passed ? 'passed' : 'failed'} /></section> : <section className="outcome-banner outcome-running"><div><strong>The agent is working</strong><span>Results will appear here when the evaluation finishes.</span></div><Status value={run.data.state} /></section>}
    <section className="run-facts"><Data label="Agent behavior" value={`${run.data.harness_config_id} / ${run.data.harness_version}`} /><Data label="Started" value={formatDate(run.data.created_at)} /><Data label="Time taken" value={duration(run.data)} /><Data label="Finished because" value={run.data.termination_reason ?? 'normal completion'} /></section>
    {prepare.data && <section className="export-banner"><GitBranch size={20} /><div><strong>{prepare.data.branch_name}</strong><span>Prepared on this computer. Nothing was sent to GitHub.</span></div><Status value={prepare.data.state} /></section>}
    <div className="result-sections">
      <div className="result-summary-grid">
        <section className="panel"><PanelTitle title="Checks" />{evaluation.data ? <EvaluationView evaluation={evaluation.data} /> : <EmptyState title="Checks are still running" detail="Test results will appear when the agent finishes." />}</section>
        <section className="panel"><PanelTitle title="Code changes" />{artifactId ? <a className="artifact-link" href={`/api/artifacts/${artifactId}`}><FileDiff size={18} /><div><strong>Download the final patch</strong><span>Verified before download</span></div><Download size={16} /></a> : <EmptyState title="No code changes yet" detail="The final patch will appear here when it is ready." />}</section>
      </div>
      <details className="panel trace-panel activity-disclosure">
        <summary><span><strong>Agent activity</strong><small>See every step, tool call, and command</small></span><span>{events.data?.length ?? 0} steps</span></summary>
        <div className="activity-toolbar"><label className="filter-control"><Filter size={14} /><select aria-label="Filter agent activity" value={filter} onChange={(event) => setFilter(event.target.value)}><option value="all">All activity</option>{[...new Set((events.data ?? []).map((event) => event.type))].map((type) => <option key={type} value={type}>{type.replaceAll('_', ' ')}</option>)}</select></label></div>
        {visibleEvents.length ? <Trace events={visibleEvents} /> : <EmptyState title="No matching activity" detail="Choose another activity type." />}
      </details>
    </div>
  </>
}

function Comparison() {
  const runs = useQuery({ queryKey: ['runs'], queryFn: api.runs })
  const [leftId, setLeftId] = useState('')
  const [rightId, setRightId] = useState('')
  const left = runs.data?.find((run) => run.id === leftId)
  const right = runs.data?.find((run) => run.id === rightId)
  const selectable = runs.data ?? []
  return <><PageHeader title="Comparison" subtitle="Compare raw outcomes only when task revision and base commit match." /><section className="panel compare-picker"><label>Run A<select value={leftId} onChange={(event) => setLeftId(event.target.value)}><option value="">Select run</option>{selectable.map((run) => <option key={run.id} value={run.id}>{run.task_manifest_id} / {run.id.slice(0, 8)} / {run.state}</option>)}</select></label><label>Run B<select value={rightId} onChange={(event) => setRightId(event.target.value)}><option value="">Select run</option>{selectable.map((run) => <option key={run.id} value={run.id}>{run.task_manifest_id} / {run.id.slice(0, 8)} / {run.state}</option>)}</select></label></section>{left && right ? left.task_revision !== right.task_revision || left.base_commit !== right.base_commit ? <ErrorState error="Runs must use the same task revision and base commit for a controlled comparison." /> : <ComparisonTable left={left} right={right} /> : <EmptyState title="Select two runs" detail="Aligned traces and raw evaluation dimensions appear after a compatible pair is selected." />}</>
}

function Experiments() {
  const queryClient = useQueryClient()
  const tasks = useQuery({ queryKey: ['tasks'], queryFn: api.tasks })
  const harnesses = useQuery({ queryKey: ['harnesses'], queryFn: api.harnesses })
  const experiments = useQuery({ queryKey: ['experiments'], queryFn: api.experiments, refetchInterval: 2_000 })
  const [hypothesis, setHypothesis] = useState('Requiring verification preserves correctness without increasing policy violations.')
  const [baseline, setBaseline] = useState('')
  const [variant, setVariant] = useState('')
  const [taskKey, setTaskKey] = useState('')
  const [repeats, setRepeats] = useState(2)
  const runExperiment = useMutation({
    mutationFn: async () => {
      const created = await api.createExperiment({ hypothesis, baseline_harness_id: baseline, variant_harness_ids: [variant], task_keys: [taskKey], repeat_count: repeats, random_seed: 17, development_set: true })
      return api.executeExperiment(created.id, true)
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['experiments'] }),
  })
  return <><PageHeader title="Experiments" subtitle="Paired, randomized harness comparisons with explicit hypotheses and development/holdout separation." /><div className="editor-layout"><form className="panel form-panel" onSubmit={(event) => { event.preventDefault(); runExperiment.mutate() }}><PanelTitle title="Development experiment" /><label>Falsifiable hypothesis<textarea rows={3} value={hypothesis} onChange={(event) => setHypothesis(event.target.value)} /></label><label>Baseline harness<select required value={baseline} onChange={(event) => setBaseline(event.target.value)}><option value="">Select baseline</option>{harnesses.data?.map((item) => <option key={item.id} value={item.id}>{item.name} / {item.version}</option>)}</select></label><label>Variant harness<select required value={variant} onChange={(event) => setVariant(event.target.value)}><option value="">Select variant</option>{harnesses.data?.map((item) => <option key={item.id} value={item.id}>{item.name} / {item.version}</option>)}</select></label><label>Versioned task<select required value={taskKey} onChange={(event) => setTaskKey(event.target.value)}><option value="">Select task</option>{tasks.data?.map((item) => <option key={item.key} value={item.key}>{item.title} / {item.revision.slice(0, 8)}</option>)}</select></label><label>Repeat count<input type="number" min={1} max={20} value={repeats} onChange={(event) => setRepeats(event.target.valueAsNumber)} /></label>{runExperiment.error && <ErrorState error={errorMessage(runExperiment.error)} />}<button className="button" disabled={runExperiment.isPending}><Play size={16} />{runExperiment.isPending ? 'Running paired matrix...' : 'Create and run'}</button></form><section className="panel"><PanelTitle title="Experiment history" />{experiments.data?.length ? <div className="experiment-list">{experiments.data.map((item) => <article key={item.id}><div><Status value={item.status} /><strong>{item.hypothesis}</strong><span>{item.development_set ? 'Development' : 'Holdout'} / n={item.run_ids.length} / seed {item.random_seed}</span></div><div className="report-actions"><a className="icon-button" title="Download Markdown report" aria-label={`Download Markdown report ${item.id}`} href={`/api/experiments/${item.id}/report.md`}><Download size={15} /></a><a className="icon-button" title="Download JSON report" aria-label={`Download JSON report ${item.id}`} href={`/api/experiments/${item.id}/report.json`}><FileDiff size={15} /></a></div></article>)}</div> : <EmptyState title="No experiments recorded" detail="Create a controlled paired matrix from versioned tasks and harnesses." />}</section></div></>
}
function Reports() { const runs = useQuery({ queryKey: ['runs'], queryFn: api.runs }); return <><PageHeader title="Evaluations" subtitle="Open any result to see what the agent changed, whether tests passed, and every action it took." />{runs.data?.length ? <section className="panel"><PanelTitle title="All results" /><RunTable runs={runs.data.filter((run) => terminalStates.has(run.state))} /></section> : <EmptyState title="No evaluations yet" detail="Start an evaluation to see its result here." />}</> }
function SettingsView() { const health = useQuery({ queryKey: ['health'], queryFn: api.health }); return <><PageHeader title="System" subtitle="Check what is ready before starting an evaluation." />{health.data ? <div className="settings-grid">{(['database', 'artifact_store', 'docker', 'github', 'provider'] as const).map((key) => <section className="panel" key={key}><PanelTitle title={key.replace('_', ' ')} action={<Status value={health.data[key].status} />} /><p>{health.data[key].detail}</p></section>)}<section className="panel"><PanelTitle title="Safety" /><ul className="policy-list"><li><ShieldCheck size={16} />Internet access blocked during runs</li><li><Ban size={16} />Credentials never enter the workspace</li><li><FileDiff size={16} />Downloaded patches are verified</li></ul></section></div> : <Loading />}</> }

function RunTable({ runs }: { runs: Run[] }) { return <div className="table-scroll"><table className="run-table"><thead><tr><th>Run</th><th>Task</th><th>Agent behavior</th><th>Result</th><th>Started</th><th aria-label="Open result" /></tr></thead><tbody>{runs.map((run) => <tr key={run.id}><td><code>{run.id.slice(0, 8)}</code></td><td>{run.task_manifest_id}</td><td>{run.harness_config_id}</td><td><Status value={run.state} /></td><td>{formatDate(run.started_at ?? run.created_at)}</td><td><Link className="icon-button" aria-label={`Open result ${run.id}`} title="Open result" to={`/runs/${run.id}`}><ArrowRight size={16} /></Link></td></tr>)}</tbody></table></div> }
function Trace({ events }: { events: RunEvent[] }) { return <ol className="trace-list">{events.map((event) => <li key={event.id}><div className="trace-marker" /><div className="trace-content"><div><code>#{event.sequence}</code><strong>{event.type.replaceAll('_', ' ')}</strong><time>{formatTime(event.timestamp)}</time>{event.redaction_applied && <span className="redacted">redacted</span>}</div><pre>{JSON.stringify(event.payload, null, 2)}</pre></div></li>)}</ol> }
function EvaluationView({ evaluation }: { evaluation: Evaluation }) {
  return <>
    <div className="evaluation-score"><span>{evaluation.passed ? 'PASS' : 'FAIL'}</span><small>{evaluation.evaluator_version}</small></div>
    <div className="gate-list">{evaluation.gates.map((gate) => <div key={String(gate.name)}><Status value={gate.passed ? 'passed' : 'failed'} /><span>{gateLabel(String(gate.name))}</span><small>{String(gate.detail)}</small></div>)}</div>
    <details className="check-details"><summary>More details</summary><dl className="metrics-list">{Object.entries(evaluation.metrics).slice(0, 8).map(([key, value]) => <div key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd>{String(value ?? 'n/a')}</dd></div>)}</dl></details>
  </>
}
function ComparisonTable({ left, right }: { left: Run; right: Run }) { const rows = [['Harness', left.harness_config_id, right.harness_config_id], ['Version', left.harness_version, right.harness_version], ['State', left.state, right.state], ['Duration', duration(left), duration(right)], ['Events', String(left.last_event_sequence), String(right.last_event_sequence)], ['Termination', left.termination_reason ?? 'normal', right.termination_reason ?? 'normal']]; return <section className="panel"><PanelTitle title="Controlled pair" /><div className="table-scroll"><table className="comparison-table"><thead><tr><th>Dimension</th><th>Run A / {left.id.slice(0, 8)}</th><th>Run B / {right.id.slice(0, 8)}</th></tr></thead><tbody>{rows.map(([label, a, b]) => <tr key={label}><th>{label}</th><td>{a}</td><td>{b}</td></tr>)}</tbody></table></div></section> }
function Metric({ label, value }: { label: string; value: string | number }) { return <div><span>{label}</span><strong>{value}</strong></div> }
function Data({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) { return <div className="data-item"><span>{label}</span>{mono ? <code>{value}</code> : <strong>{value}</strong>}</div> }
function PanelTitle({ title, action }: { title: string; action?: React.ReactNode }) { return <div className="panel-title"><h2>{title}</h2>{action}</div> }
function Loading() { return <div className="loading"><span />Loading...</div> }
function formatDate(value: string) { return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value)) }
function formatTime(value: string) { return new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit' }).format(new Date(value)) }
function duration(run: Run) { if (!run.started_at) return 'not started'; const end = run.finished_at ? new Date(run.finished_at).getTime() : Date.now(); return `${String(Math.max(0, Math.round((end - new Date(run.started_at).getTime()) / 1000)))}s` }
function gateLabel(name: string) { return ({ setup: 'Workspace setup', required_tests: 'Task tests', regression_tests: 'Regression tests', patch_applies: 'Code patch', forbidden_paths: 'Protected files', policy: 'Safety rules', completion_contract: 'Completion details' } as Record<string, string>)[name] ?? name.replaceAll('_', ' ') }
function defaultHarness(id: string, name: string, verification: 'optional' | 'required'): HarnessCreateRequest { return { id, version: '1.0.0', name, prompt_version: 'baseline-v1', tool_policy: { allowed_tools: ['read_file', 'search', 'list_directory', 'apply_edit', 'run_tests', 'inspect_diff', 'finish'], command_allowlist: [], max_read_bytes: 200000, max_search_results: 200, max_directory_depth: 5 }, planning_policy: 'single-pass', context_policy: 'targeted', memory_policy: 'ephemeral-summary', verification_policy: verification, provider_label: 'fake', model_label: 'scripted-v1', max_iterations: 20, max_tool_calls: 50, model_settings: {} } }
