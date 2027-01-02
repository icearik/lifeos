import { useEffect, useState } from "react";
import { Api, Account, DocumentRecord, errorMessage, isAbort } from "./api";
import { timestamp } from "./format";
import { Button, Empty, Loading, Notice } from "./ui";
export function DataPage({
  api,
  workspace,
  accounts,
  moreAccounts,
  loadMoreAccounts,
  accountError,
  refresh,
}: {
  api: Api;
  workspace: string;
  accounts: Account[];
  moreAccounts: boolean;
  loadMoreAccounts: () => void;
  accountError: string;
  refresh: () => void;
}) {
  const [docs, setDocs] = useState<DocumentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");
  const [more, setMore] = useState(false);
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const c = new AbortController();
    setLoading(true);
    setErr("");
    api
      .documents(workspace, offset, c.signal)
      .then((rows) => {
        if (!c.signal.aborted) {
          setDocs((prev) => (offset === 0 ? rows : [...prev, ...rows]));
          setMore(rows.length === 100);
        }
      })
      .catch((e) => {
        if (!isAbort(e) && !c.signal.aborted) setErr(errorMessage(e));
      })
      .finally(() => {
        if (!c.signal.aborted) setLoading(false);
      });
    return () => c.abort();
  }, [api, workspace, offset, revision]);
  return (
    <>
      <div className="page-heading">
        <div>
          <p className="eyebrow">YOUR WORKSPACE</p>
          <h1>Data library</h1>
          <p className="subtle">
            Accounts and documents available to your authorized workspace.
          </p>
        </div>
        <Button
          onClick={() => {
            refresh();
            setOffset(0);
            setRevision((x) => x + 1);
          }}
        >
          Refresh
        </Button>
      </div>
      <section className="panel data-panel">
        <h2>Workspace identifier</h2>
        <p className="muted">
          Use this identifier only in the trusted local setup commands.
        </p>
        <code className="workspace-id">{workspace}</code>
      </section>
      <section className="panel data-panel">
        <div className="panel-heading">
          <div>
            <h2>Financial accounts</h2>
            <p className="muted">{accounts.length} loaded</p>
          </div>
        </div>
        {accountError && <Notice tone="error">{accountError}</Notice>}
        {accounts.length ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Type</th>
                  <th>Currency</th>
                </tr>
              </thead>
              <tbody>
                {accounts.map((a) => (
                  <tr key={a.account_id}>
                    <td>
                      <div>{a.account_name}</div>
                      <code className="breakable muted">{a.account_id}</code>
                    </td>
                    <td>{a.account_type}</td>
                    <td>{a.currency}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty title="No owned accounts">
            Follow the synthetic data setup in the sprint guide. Unassigned
            legacy data is not visible here.
          </Empty>
        )}
        {moreAccounts && (
          <Button onClick={loadMoreAccounts}>Load more accounts</Button>
        )}
      </section>
      <section className="panel data-panel">
        <div className="panel-heading">
          <div>
            <h2>Indexed documents</h2>
            <p className="muted">{docs.length} loaded</p>
          </div>
        </div>
        {err && <Notice tone="error">{err}</Notice>}
        {docs.length ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Document</th>
                  <th>Source key</th>
                  <th>Updated</th>
                </tr>
              </thead>
              <tbody>
                {docs.map((d) => (
                  <tr key={d.document_id}>
                    <td>{d.title}</td>
                    <td className="breakable">{d.source_key}</td>
                    <td>{timestamp(d.updated_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          !loading && (
            <Empty title="No indexed documents">
              Index a synthetic document with the trusted RAG CLI and specify
              this workspace ID.
            </Empty>
          )
        )}
        {loading ? (
          <Loading />
        ) : (
          more && (
            <Button onClick={() => setOffset(docs.length)}>
              Load more documents
            </Button>
          )
        )}
      </section>
      <Notice>
        Data uploads are intentionally not exposed in this sprint. Use the
        existing trusted ingestion and indexing commands.
      </Notice>
    </>
  );
}
