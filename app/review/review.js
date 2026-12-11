import {createDashboard} from './app.js';
import {createApiAdapter} from './api-adapter.js';

export function startDashboard(document, location, fetchRequest = globalThis.fetch) {
  const api = createApiAdapter(fetchRequest);
  const submittedInputs = new Map();

  const adapter = {
    list: api.list,

    detail: async (id) => {
      const grade = await api.detail(id);
      const input = submittedInputs.get(id);

      if (!input) return grade;

      return {
        ...grade,
        question: input.question,
        student_answer: input.student_answer,
      };
    },

    submit: async (id, input, retry) => {
      const grade = await api.submit(id, input, retry);
      const {question, student_answer} = input;

      submittedInputs.set(id, {question, student_answer});

      return {...grade, question, student_answer};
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