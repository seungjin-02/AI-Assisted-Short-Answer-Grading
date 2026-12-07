export function gradeForm() {
  return `<section id="grading-tools" class="query-shell grade-shell" aria-labelledby="grade-title" hidden>
    <h2 id="grade-title">채점 입력</h2>
    <form id="grade-form">
      <fieldset>
        <label>문제<textarea name="question" rows="2" required></textarea></label>
        <div class="grade-answers">
          <label>모범 답안<textarea name="reference_answer" rows="5" required></textarea></label>
          <label>학생 답안<textarea name="student_answer" rows="5" required></textarea></label>
        </div>
        <label>필수 조건<textarea name="required_conditions" rows="4" required aria-describedby="conditions-note"></textarea></label>
        <p id="conditions-note" class="input-note">조건을 한 줄에 하나씩 입력하세요.</p>
        <div class="query-actions"><button type="submit">채점 요청</button></div>
      </fieldset>
      <p id="grade-progress" class="grade-message" role="status"></p>
      <p id="grade-error" class="grade-message input-error" role="alert"></p>
      <p id="grade-request" class="input-note" hidden>요청 ID <code></code></p>
    </form>
  </section>`;
}

const fields = [
  ['question', '문제', 500],
  ['reference_answer', '모범 답안', 1000],
  ['student_answer', '학생 답안', 1000],
  ['required_conditions', '필수 조건', 500],
];

export function bindGradeForm(document, submit, onSuccess) {
  const form = document.getElementById('grade-form');
  const inputs = form.querySelector('fieldset');
  const progress = document.getElementById('grade-progress');
  const error = document.getElementById('grade-error');
  const request = document.getElementById('grade-request');
  let lastAttempt;

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (inputs.disabled) return;
    progress.textContent = '';
    error.textContent = '';
    const input = {};
    for (const [name, label, maximum] of fields) {
      const field = form.elements.namedItem(name);
      const value = field.value.trim();
      const values = name === 'required_conditions'
        ? value.split(/\r?\n/).map(line => line.trim()).filter(Boolean)
        : [value];
      if (!values.length || values.some(line => !line || [...line].length > maximum)) {
        const unit = name === 'required_conditions' ? '한 줄에 ' : '';
        error.textContent = `${label}은(는) ${unit}1~${maximum}자로 입력하세요.`;
        field.focus();
        return;
      }
      input[name] = name === 'required_conditions' ? values : values[0];
    }

    const payload = JSON.stringify(input);
    const retry = lastAttempt?.payload === payload;
    const id = retry ? lastAttempt.id : document.defaultView.crypto.randomUUID();
    lastAttempt = {id, payload};
    request.querySelector('code').textContent = id;
    request.hidden = false;
    inputs.disabled = true;
    progress.textContent = '채점 결과를 기다리는 중입니다.';

    let grade;
    try {
      grade = await submit(id, input, retry);
    } catch (failure) {
      progress.textContent = '';
      error.textContent = `${failure.userMessage ?? '채점 결과를 확인하지 못했습니다.'} 같은 입력으로 다시 요청하면 저장 여부를 먼저 확인합니다.`;
      return;
    } finally {
      inputs.disabled = false;
    }

    lastAttempt = undefined;
    form.elements.namedItem('student_answer').value = '';
    progress.textContent = '채점 결과를 저장했습니다.';
    onSuccess(grade);
  });
}
