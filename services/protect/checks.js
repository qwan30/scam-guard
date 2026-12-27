"use strict";
(() => {
  const check=id=>el("check-"+id);
  const panel=check("panel");
  const form=check("form");
  const text=check("text");
  const image=check("image");
  const consent=check("consent");
  const status=check("status");
  const warning=check("warning");
  const states=new Map([
    ["EMPTY","Chưa gửi nội dung."],
    ["RETRY","Gửi lại đúng nội dung ban đầu và xác nhận lại sự đồng ý."],
    ["SCANNING","Đang đọc ảnh…"],
    ["QUEUED","Đang chờ kiểm tra…"],
    ["PROCESSING","Đang kiểm tra…"],
    ["CANCELLED","Đã hủy kiểm tra. Bạn vẫn có thể rút lại sự đồng ý."],
    ["FAILED","Không thể hoàn tất kiểm tra. Hãy rút lại sự đồng ý để bắt đầu lại."],
    ["EXPIRED","Kết quả đã hết hạn. Hãy rút lại sự đồng ý để bắt đầu lại."],
    ["WITHDRAWN","Đã rút lại sự đồng ý."]
  ]);
  const labels=new Map([
    ["SUSPICIOUS","Có dấu hiệu đáng ngờ."],
    ["UNCERTAIN","Chưa đủ căn cứ kết luận."],
    ["NO_OBVIOUS_SIGNALS","Chưa thấy dấu hiệu rõ ràng."]
  ]);
  const advice=new Map([
    ["VERIFY_OTP","Nội dung có nhắc đến mã OTP. Không chia sẻ mã này."],
    ["VERIFY_PASSWORD","Nội dung có nhắc đến mật khẩu. Không chia sẻ mật khẩu."],
    ["VERIFY_TRANSFER","Có dấu hiệu yêu cầu chuyển tiền. Kiểm tra người nhận và số tiền."],
    ["VERIFY_URGENCY","Có dấu hiệu thúc ép. Hãy dừng lại trước khi quyết định."],
    ["VERIFY_LINK","Phát hiện liên kết. Không mở liên kết hoặc quét mã từ nguồn đáng ngờ."],
    ["VERIFY_INDEPENDENTLY","Kiểm tra này có thể bỏ sót dấu hiệu lừa đảo."],
    ["INSUFFICIENT_CONTEXT","Thông tin còn thiếu hoặc khó nhận biết."]
  ]);
  const sources=new Map([["TEXT","Văn bản"],["IMAGE","Ảnh"],["MIXED","Văn bản và ảnh"]]);
  const problems=new Map([
    ["TLS_REQUIRED","Cần kết nối bảo mật để gửi nội dung."],
    ["FILE_MISMATCH","Nội dung không khớp với lần gửi trước."],
    ["INVALID_CHECK","Kiểm tra lại văn bản, ảnh và sự đồng ý."],
    ["STALE_CHECK","Lần kiểm tra đã thay đổi. Hãy cập nhật trạng thái."],
    ["AUTHENTICATION_REQUIRED",errors.AUTHENTICATION_REQUIRED]
  ]);
  let generation, pendingText, timer, displayed;
  let sending=false;
  let revision=0;

  function validate(){
    const file=image.files[0];
    const invalid=file && (!["image/png","image/jpeg"].includes(file.type) ||
      !file.size || file.size>10000000);
    warning.textContent=invalid ? "Chọn ảnh PNG hoặc JPEG không rỗng, tối đa 10 MB." : "";
    check("submit").disabled=sending || invalid || !consent.checked || !(text.value.trim() || file);
  }
  function clearResult(){
    displayed=undefined;
    check("advice").textContent="";
    check("reference").textContent="";
    check("result").removeAttribute("data-state");
    status.textContent="";
  }
  function renderCheck(data){
    const state=data.status;
    const ready=state==="READY";
    const message=ready ? labels.get(data.label) : states.get(state);
    if(!message || !data.generation || data.error==="STALE_CHECK" ||
        (ready && (!advice.has(data.advice_key) || !data.id || !sources.has(data.source)))) throw Error();
    if(["QUEUED","PROCESSING","SCANNING","READY"].includes(state)){
      timer=setTimeout(()=>request("status",true),ready ? 15000 : 1500);
    }
    const summary=JSON.stringify([data.generation,state,data.label,data.id,data.advice_key,data.source,data.error]);
    if(summary===displayed) return;
    clearResult();
    displayed=summary;
    generation=data.generation;
    if(state!=="SCANNING") pendingText=undefined;
    if(!["EMPTY","RETRY"].includes(state)) form.reset();
    form.hidden=!["EMPTY","RETRY"].includes(state);
    check("withdraw").hidden=["EMPTY","WITHDRAWN"].includes(state);
    check("cancel").hidden=!["QUEUED","PROCESSING"].includes(state);
    check("new").hidden=state!=="WITHDRAWN";
    check("refresh").hidden=["EMPTY","WITHDRAWN"].includes(state);
    if(ready){
      check("result").dataset.state=data.label;
      check("advice").textContent=advice.get(data.advice_key)+
        " Chưa xác minh danh tính người gửi. Hãy tự tìm kênh chính thức để liên hệ. Không dùng số điện thoại hay liên kết trong tin nhắn.";
    }
    if(data.id) check("reference").textContent=sources.get(data.source)+" · Mã kiểm tra "+data.id;
    status.textContent=message;
    warning.textContent=data.error ? problems.get(data.error) || "Hãy cập nhật trạng thái để kiểm tra lại." : "";
  }
  async function request(step,automatic=false){
    if(sending || !panel.open || document.hidden) return;
    if(step==="submit" && (form.hidden || check("submit").disabled)) return;
    clearTimeout(timer);
    sending=true;
    const before=revision;
    const command={action:"check-"+step,generation};
    const focus=document.activeElement;
    panel.querySelectorAll("input,textarea,button").forEach(node=>node.disabled=true);
    if(!automatic){
      clearResult();
      warning.textContent="";
      status.textContent="Đang cập nhật…";
    }
    const file=image.files[0];
    try{
      if(step==="submit"){
        command.consent=consent.checked;
        if(text.value.trim()) command.text=text.value;
        pendingText=file ? command.text : undefined;
        form.reset();
        if(file){
          command.media=file.type;
          command.content=await readUpload(file);
        }
      }else if(step!=="status"){
        pendingText=undefined;
      }
      let data=await post("/wallet",command);
      if(before!==revision) return;
      if(data.status==="RETRY" && data.resume_text===true && data.generation===generation &&
          !data.error && pendingText && panel.open && !document.hidden){
        const resume={action:"check-status",generation,text:pendingText};
        pendingText=undefined;
        data=await post("/wallet",resume);
        if(before!==revision) return;
      }
      if(data.error==="STALE_CHECK") generation=undefined;
      if(data.error) warning.textContent=problems.get(data.error) || "";
      renderCheck(data);
      if(step!=="status") check("result").focus();
    }catch{
      if(before!==revision) return;
      clearResult();
      pendingText=undefined;
      form.reset();
      form.hidden=true;
      for(const action of ["cancel","withdraw","new"]) check(action).hidden=true;
      check("refresh").hidden=false;
      status.textContent=warning.textContent || "Chưa xác định kết quả. Hãy cập nhật trạng thái.";
      warning.textContent="";
    }finally{
      sending=false;
      panel.querySelectorAll("input,textarea,button").forEach(node=>node.disabled=false);
      check("submit").disabled=true;
      if(before!==revision) request("status");
      else if(automatic && panel.contains(focus) && document.activeElement===document.body){
        (focus.hidden ? check("result") : focus).focus({preventScroll:true});
      }
    }
  }
  text.oninput=image.onchange=()=>{consent.checked=false;validate();};
  consent.onchange=validate;
  form.onsubmit=event=>{event.preventDefault();request("submit");};
  for(const step of ["cancel","withdraw","new"]) check(step).onclick=()=>request(step);
  check("refresh").onclick=()=>request("status");
  function visibility(){
    revision++;
    pendingText=undefined;
    clearTimeout(timer);
    clearResult();
    warning.textContent="";
    form.reset();
    form.hidden=true;
    for(const step of ["cancel","withdraw","new","refresh"]) check(step).hidden=true;
    request("status");
  }
  panel.ontoggle=visibility;
  document.addEventListener("visibilitychange",visibility);
})();
