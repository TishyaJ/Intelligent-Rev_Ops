import { useEffect, useState } from 'react';

import { api } from '../api';

export default function KnowledgePanel() {
  const [documents, setDocuments] = useState([]);
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [sourceUrl, setSourceUrl] = useState('');
  const [message, setMessage] = useState('');

  const loadDocuments = async () => {
    try {
      const response = await api.listKnowledgeDocuments();
      setDocuments(response.documents);
    } catch (error) {
      setMessage(`Could not load knowledge sources: ${error.message}`);
    }
  };

  useEffect(() => {
    let cancelled = false;
    api.listKnowledgeDocuments()
      .then((response) => {
        if (!cancelled) setDocuments(response.documents);
      })
      .catch((error) => {
        if (!cancelled) setMessage(`Could not load knowledge sources: ${error.message}`);
      });
    return () => { cancelled = true; };
  }, []);

  const submit = async (event) => {
    event.preventDefault();
    setMessage('');
    try {
      await api.createKnowledgeDocument({ title, content, source_url: sourceUrl || null });
      setTitle('');
      setContent('');
      setSourceUrl('');
      setMessage('Source saved. It will be available to the next agent run.');
      await loadDocuments();
    } catch (error) {
      setMessage(`Source was not saved: ${error.message}`);
    }
  };

  return (
    <section>
      <h3 style={{ marginTop: 0 }}>Trusted knowledge</h3>
      <p style={{ color: 'var(--muted)', fontSize: 12 }}>
        Add product facts or approved playbooks. Instruction-like content is rejected before it can reach an LLM.
      </p>
      <form onSubmit={submit}>
        <input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Source title" required />
        <input value={sourceUrl} onChange={(event) => setSourceUrl(event.target.value)} placeholder="Optional source URL" />
        <textarea value={content} onChange={(event) => setContent(event.target.value)} placeholder="Approved facts or playbook content" required rows={8} />
        <button type="submit" className="btn-primary">Add trusted source</button>
      </form>
      {message && <p style={{ fontSize: 12, color: 'var(--muted)' }}>{message}</p>}
      <div style={{ marginTop: 16 }}>
        {documents.map((document) => <p key={document.id} style={{ fontSize: 12 }}>{document.title} · {document.status}</p>)}
        {documents.length === 0 && <p style={{ color: 'var(--muted)', fontSize: 12 }}>No sources yet.</p>}
      </div>
    </section>
  );
}
