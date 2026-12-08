import {createDashboard} from './app.js';
import {createApiAdapter} from './api-adapter.js';
import {gradePage, GradeNotFound} from './display-contract.js';

function submittedIds(storage) {
  try {
    const ids = JSON.parse(storage.sessionStorage.getItem('grading-review-requests') ?? '[]');
    return Array.isArray(ids) ? ids.filter(id => typeof id === 'string' && id.length === 36) : [];
  } catch {
    return [];
  }
}

export function startDashboard(document, location, fetchRequest = globalThis.fetch) {
  const api = createApiAdapter(fetchRequest);
  const submitted = new Map(submittedIds(document.defaultView).map(id => [id, null]));
  function saveSubmittedIds() {
    try {
      document.defaultView.sessionStorage.setItem('grading-review-requests', JSON.stringify([...submitted.keys()]));
    } catch {
      // The current page retains the submitted results when storage is unavailable.
    }
  }
  async function loadSubmitted(id) {
    if (submitted.get(id)) return submitted.get(id);
    try {
      const grade = await api.detail(id);
      submitted.set(id, grade);
      return grade;
    } catch (error) {
      if (!(error instanceof GradeNotFound)) throw error;
      submitted.delete(id);
      saveSubmittedIds();
      return null;
    }
  }
  const adapter = {
    list: async (query) => {
      const grades = (await Promise.all([...submitted.keys()].map(loadSubmitted))).filter(Boolean);
      return gradePage(grades, query);
    },
    detail: async (id, source) => {
      if (source === 'list' && submitted.has(id)) {
        const grade = await loadSubmitted(id);
        if (grade === null) throw new GradeNotFound();
        return grade;
      }
      const grade = await api.detail(id);
      const input = submitted.get(id);
      return input?.student_answer === undefined
        ? grade
        : {...grade, student_answer: input.student_answer, question: input.question};
    },
    submit: async (id, input, retry) => {
      const result = await api.submit(id, input, retry);
      const grade = {...result, student_answer: input.student_answer, question: input.question};
      submitted.set(id, grade);
      saveSubmittedIds();
      return grade;
    },
  };
  const controller = createDashboard(adapter, document);

  function restoreDetail() {
    const url = new URL(location.href);
    const id = url.searchParams.get('request_id');
    if (!id && controller.state.detailSource === null) return;
    controller.close();
    controller.setIdDraft(id ?? '');
    if (id) {
      const source = url.searchParams.get('source') === 'list' ? 'list' : 'direct';
      controller.lookupId(source);
    }
  }

  const ready = controller.load(controller.state.query);
  restoreDetail();
  document.defaultView.addEventListener('popstate', restoreDetail);
  return {controller, ready};
}

if (typeof document !== 'undefined') startDashboard(document, location);
