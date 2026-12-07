import {ResponseDataError, GradeNotFound, displayGrade} from './display-contract.js';

async function readGrade(response, id) {
  let record;
  try {
    record = await response.json();
  } catch {
    throw new ResponseDataError('Invalid response JSON');
  }
  const grade = displayGrade(record);
  if (grade.request_id !== id) throw new ResponseDataError('Unexpected request ID');
  return grade;
}

const submitErrors = {
  422: '입력 형식을 확인해 주세요.',
  502: 'AI의 채점 응답을 처리하지 못했습니다.',
  504: 'AI의 채점 응답 시간이 초과되었습니다.',
};

export function createApiAdapter(fetchRequest = globalThis.fetch) {
  async function detail(id) {
    const response = await fetchRequest(`/grades/${encodeURIComponent(id)}`, {cache:'no-store'});
    if (response.status === 404) throw new GradeNotFound();
    if (!response.ok) throw new Error('Grade request failed');
    return readGrade(response, id);
  }

  return {
    detail,
    async submit(id, input, retry) {
      if (retry) {
        try {
          return await detail(id);
        } catch (error) {
          if (!(error instanceof GradeNotFound)) throw error;
        }
      }
      const response = await fetchRequest('/grade', {
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify({request_id:id, input}),
        cache:'no-store',
      });
      if (response.status === 409) return detail(id);
      if (!response.ok) {
        const error = new Error(submitErrors[response.status]);
        error.userMessage = submitErrors[response.status] ?? '채점 결과를 확인하지 못했습니다.';
        throw error;
      }
      return readGrade(response, id);
    },
  };
}
