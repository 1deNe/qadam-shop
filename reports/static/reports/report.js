document.querySelectorAll('[data-report-question]').forEach(button=>{
  button.addEventListener('click',()=>{
    const input=document.getElementById('id_question');
    input.value=button.dataset.reportQuestion;
    input.focus();
  });
});
document.querySelector('.report-form')?.addEventListener('submit',event=>{
  const button=event.target.querySelector('button[type="submit"]');
  if(button){button.disabled=true;button.textContent='Есеп дайындалып жатыр…';}
});
