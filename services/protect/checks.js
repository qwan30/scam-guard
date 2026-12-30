"use strict";
(() => {
  const form=el("url-scan-form");
  const input=el("url-scan-input");
  const submit=el("url-scan-submit");
  const result=el("url-scan-result");
  if(!form || !input || !submit || !result) return;
  const labels={
    ALLOW_WITH_CAUTION:"Chưa thấy tín hiệu rõ ràng. Vẫn nên tự xác minh người gửi.",
    REVIEW:"Có tín hiệu đáng ngờ. Không mở liên kết nếu bạn chưa xác minh nguồn gửi.",
    BLOCK:"Đã phát hiện tín hiệu nguy hiểm. Không mở liên kết này."
  };
  const errors={
    INVALID_URL:"Liên kết không hợp lệ hoặc trỏ đến địa chỉ nội bộ."
  };
  form.onsubmit=async event=>{
    event.preventDefault();
    if(!input.value.trim()) return;
    submit.disabled=true;
    form.setAttribute("aria-busy","true");
    result.dataset.state="PENDING";
    result.textContent="Đang kiểm tra liên kết…";
    const label=submit.textContent;
    submit.textContent="Đang kiểm tra…";
    try{
      const data=await post("/wallet",{action:"url-scan",url:input.value.trim()});
      if(data.error){
        result.dataset.state=data.error;
        result.textContent=errors[data.error] || "Không thể kiểm tra liên kết. Hãy thử lại.";
        result.focus({preventScroll:true});
        return;
      }
      if(!labels[data.action] || !Number.isInteger(data.score)) throw Error();
      const reasons=data.reasons?.length ? " Lý do: "+data.reasons.join("; "):"";
      result.dataset.state=data.action;
      result.textContent=labels[data.action]+" Điểm "+data.score+"/100."+reasons;
      result.focus({preventScroll:true});
    }catch{
      result.dataset.state="ERROR";
      result.textContent="Không thể kiểm tra liên kết. Hãy kiểm tra lại định dạng URL.";
      result.focus({preventScroll:true});
    }finally{
      form.setAttribute("aria-busy","false");
      submit.disabled=false;
      submit.textContent=label;
    }
  };
})();

(() => {
  const check=id=>el("check-"+id);
  const panel=check("panel");
  const form=check("form");
  const text=check("text");
  const image=check("image");
  const consent=check("consent");
  const status=check("status");
  const warning=check("warning");
  if(!panel || !form || !text || !image || !consent || !status || !warning) return;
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

  let transfer, source, imageGeneration;
  let linkRevision=0;
  const link=check("link");
  const linkStatus=check("link-status");
  function hideLink(message=""){
    linkRevision++;
    if(!link || !linkStatus) return;
    link.hidden=true;
    link.onclick=null;
    if(linkStatus.textContent!==message) linkStatus.textContent=message;
  }
  async function showLink(){
    if(!transfer || !source || !panel.open || document.hidden) return hideLink();
    const seq=++linkRevision;
    const target={id:transfer.id,version:transfer.version,check:source.id,generation:source.generation};
    try{
      const state=await post("/wallet",{action:"link-status",...target});
      if(seq!==linkRevision) return;
      if(typeof state.linked!=="boolean") throw Error();
      const name=money(transfer.amount)+" đến "+transfer.recipient;
      if(state.linked) return hideLink("Đã gắn ảnh với giao dịch "+name+". Ảnh chưa xác minh người nhận. Rút lại sự đồng ý sẽ gỡ ảnh và yêu cầu đánh giá lại.");
      const message="Chỉ gắn ảnh nếu ảnh này liên quan đến giao dịch "+name+". Hãy đối chiếu số tiền và tài khoản. Ảnh không xác minh người nhận. Ví sẽ hủy xác nhận cũ và đánh giá lại.";
      if(linkStatus.textContent!==message) linkStatus.textContent=message;
      link.onclick=()=>run("link",target);
      link.hidden=false;
    }catch{
      if(seq===linkRevision) hideLink("Chưa rõ ảnh đã được gắn hay chưa. Hãy cập nhật trạng thái giao dịch và kết quả kiểm tra.");
    }
  }
  document.addEventListener("wallet-view",({detail})=>{
    transfer=["ALLOW_READY","WARN_PENDING","STEP_UP_PENDING","RETRY_REQUIRED"].includes(detail?.transfer?.state) ? detail : undefined;
    showLink();
  });

  function validate(){
    const file=image.files[0];
    const invalid=file && (!["image/png","image/jpeg"].includes(file.type) ||
      !file.size || file.size>10000000);
    warning.textContent=invalid ? "Chọn ảnh PNG hoặc JPEG không rỗng, tối đa 10 MB." : "";
    check("submit").disabled=sending || invalid || !consent.checked || !(text.value.trim() || file);
  }
  function clearResult(){
    displayed=undefined;
    source=undefined;
    showLink();
    check("advice").textContent="";
    check("reference").textContent="";
    check("result").removeAttribute("data-state");
    check("result").removeAttribute("data-tone");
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
    if(summary===displayed){
      showLink();
      return;
    }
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
    check("result").dataset.state=ready ? data.label : state;
    if(ready){
      if(["IMAGE","MIXED"].includes(data.source)){
        source=data;
        imageGeneration=data.generation;
        showLink();
      }
      check("result").dataset.tone=data.label;
      check("advice").textContent=advice.get(data.advice_key)+
        " Chưa xác minh danh tính người gửi. Hãy tự tìm kênh chính thức để liên hệ. Không dùng số điện thoại hay liên kết trong tin nhắn.";
    }
    if(data.id) check("reference").textContent=sources.get(data.source)+" · Mã kiểm tra "+data.id;
    status.textContent=message;
    warning.textContent=data.error ? problems.get(data.error) || "Hãy cập nhật trạng thái để kiểm tra lại." : "";
    status.dataset.state=state;
  }
  async function request(step,automatic=false){
    if(sending || !panel.open || document.hidden) return;
    if(step==="submit" && (form.hidden || check("submit").disabled)) return;
    clearTimeout(timer);
    sending=true;
    const before=revision;
    const withdrawingImage=step==="withdraw" && Boolean(imageGeneration);
    const command={action:"check-"+step,generation};
    const focus=document.activeElement;
    panel.setAttribute("aria-busy","true");
    panel.querySelectorAll("input,textarea,button:not(#check-link)").forEach(node=>node.disabled=true);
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
      if(!withdrawingImage && imageGeneration && (data.error==="STALE_CHECK" || data.generation!==imageGeneration ||
          ["WITHDRAWN","EXPIRED"].includes(data.status))){
        imageGeneration=undefined;
        if(transfer || busy) evidenceChanged();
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
      if(withdrawingImage){
        imageGeneration=undefined;
        if(transfer || busy) evidenceChanged();
      }
      sending=false;
      panel.setAttribute("aria-busy","false");
      panel.querySelectorAll("input,textarea,button:not(#check-link)").forEach(node=>node.disabled=false);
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

(() => {
  const panel=el("deletion-panel");
  const latest=el("deletion-latest");
  const older=el("deletion-older");
  const status=el("deletion-status");
  const list=el("deletion-list");
  const states=new Map([
    ["RECEIVED","Đã nhận yêu cầu xóa."],
    ["ACCESS_REVOKED","Đã thu hồi quyền truy cập. Đang chờ xóa."],
    ["ENUMERATING","Đang xác định các bản cần xóa."],
    ["PURGING","Đang xóa dữ liệu."],
    ["VERIFYING","Đang xác minh kết quả xóa."],
    ["PARTIAL","Chưa xóa hết. Hệ thống sẽ thử lại."],
    ["BLOCKED","Cần xem xét thêm. Hãy liên hệ hỗ trợ qua kênh chính thức."],
    ["COMPLETED_ONLINE","Đã xóa trực tuyến. Bản sao lưu vẫn đang chờ xóa."],
    ["COMPLETED","Đã hoàn tất yêu cầu xóa."]
  ]);
  let revision=0;
  async function show(cursor=""){
    const request=++revision;
    list.replaceChildren();
    status.textContent="";
    older.hidden=true;
    if(!panel.open || document.hidden) return;
    latest.disabled=true;
    status.textContent="Đang tải biên nhận…";
    try{
      const page=await post("/wallet",{action:"deletions",cursor});
      if(request!==revision) return;
      const rows=page.items.map(item=>{
        const row=document.createElement("li");
        row.textContent=states.get(item.status) || "Chưa rõ kết quả xóa.";
        const detail=document.createElement("small");
        detail.textContent="Mã biên nhận "+item.id+" · Cập nhật "+time(item.updated_at);
        row.append(detail);
        if(item.status==="COMPLETED_ONLINE"){
          const backup=document.createElement("p");
          backup.textContent="Thời điểm sớm nhất có thể hoàn tất là "+time(item.eligible_completion_at)+". Hãy kiểm tra lại sau thời điểm này.";
          row.append(backup);
        }
        return row;
      });
      list.append(...rows);
      status.textContent=rows.length ? "Có "+rows.length+" biên nhận trên trang này." : "Chưa có yêu cầu xóa ảnh.";
      older.hidden=!page.next_cursor;
      older.onclick=()=>show(page.next_cursor);
      if(cursor) status.focus();
    }catch{
      if(request===revision) status.textContent="Chưa tải được biên nhận. Hãy cập nhật lại.";
    }finally{
      if(request===revision) latest.disabled=false;
    }
  }
  panel.ontoggle=latest.onclick=()=>show();
  document.addEventListener("visibilitychange",()=>show());
})();

(() => {
  const panel=el("payee-panel");
  const target=el("payee-target");
  const status=el("payee-status");
  const controls=el("payee-controls");
  const consent=el("payee-consent");
  const verify=el("payee-verify");
  const withdraw=el("payee-withdraw");
  const refresh=el("payee-refresh");
  const messages=new Map([
    ["EMPTY","Chưa đối chiếu tên."],
    ["EXISTING","Đang có sự đồng ý đối chiếu tên từ một yêu cầu trước. Bạn có thể rút lại bên dưới."],
    ["PENDING","Chưa có kết quả đối chiếu. Hãy cập nhật hoặc đồng ý và thử lại."],
    ["WITHDRAWN","Đã rút lại sự đồng ý đối chiếu tên."],
    ["EXPIRED","Kết quả đã hết hiệu lực."],
    ["UNAVAILABLE","Chưa thể đối chiếu tên. Hãy thử lại sau."],
    ["MATCH","Tên dự kiến trong danh bạ khớp với tên đăng ký."],
    ["CLOSE_MATCH","Tên dự kiến trong danh bạ gần giống tên đăng ký nhưng chưa khớp. Hãy kiểm tra lại trước khi chuyển tiền."],
    ["NO_MATCH","Tên dự kiến trong danh bạ không khớp với tên đăng ký. Hãy dừng lại và kiểm tra tài khoản."]
  ]);
  let transfer, generation, poll, expiry;
  let requestId=0;
  let writing=false;

  function clear(){
    clearTimeout(poll);
    clearTimeout(expiry);
    generation=undefined;
    controls.hidden=withdraw.hidden=true;
    consent.checked=false;
    verify.disabled=true;
    status.textContent="";
  }
  function display(data){
    if(typeof data.generation!=="string" || !data.generation || typeof data.active!=="boolean") throw Error();
    clearTimeout(expiry);
    if(generation!==data.generation || data.error) consent.checked=false;
    generation=data.generation;
    withdraw.hidden=!data.active;
    controls.hidden=!transfer || Boolean(data.error);
    verify.disabled=!consent.checked;
    let message=messages.get(data.status);
    if(data.error){
      message=data.error==="VERSION_CONFLICT" ? errors.VERSION_CONFLICT :
        "Chưa xác định kết quả. Hãy cập nhật lại.";
    }else if(["MATCH","CLOSE_MATCH","NO_MATCH"].includes(data.status)){
      const remaining=Date.parse(data.expires_at)-Date.now();
      if(!transfer || !data.active || !Number.isFinite(remaining)) throw Error();
      if(remaining>0){
        message+=" Có hiệu lực đến "+time(data.expires_at)+".";
        expiry=setTimeout(()=>{
          status.textContent=messages.get("EXPIRED");
          consent.checked=false;
          verify.disabled=true;
        },remaining);
      }else message=messages.get("EXPIRED");
    }
    if(!message) throw Error();
    if(status.textContent!==message) status.textContent=message;
    if(!data.error && (data.active || transfer)){
      poll=setTimeout(()=>request("status",true),data.status==="PENDING" ? 3000 : 15000);
    }
  }
  async function request(step,automatic=false){
    if(!panel.open || document.hidden || panel.hidden || writing) return;
    if(step==="verify" && (!transfer || controls.hidden || !consent.checked)) return;
    if(step==="withdraw" && withdraw.hidden) return;
    const command={action:"payee-"+step};
    if(step!=="withdraw" && transfer) Object.assign(command,{id:transfer.id,version:transfer.version});
    if(step!=="status"){
      if(!generation) return;
      command.generation=generation;
      if(step==="verify") command.consent=true;
      writing=true;
    }
    clearTimeout(poll);
    const seq=++requestId;
    if(!automatic){
      clear();
      refresh.disabled=true;
      status.textContent="Đang cập nhật…";
    }
    try{
      const result=await post("/wallet",command);
      if(seq===requestId) display(result);
    }catch{
      if(seq!==requestId) return;
      clear();
      status.textContent="Chưa xác định kết quả. Hãy cập nhật lại.";
    }finally{
      if(step!=="status"){
        writing=false;
        if(seq!==requestId) request("status");
        else if(document.activeElement===document.body) status.focus();
      }
      if(seq===requestId) refresh.disabled=false;
    }
  }
  function reset(){
    requestId++;
    clear();
    target.textContent="";
    if(!panel.open || document.hidden || panel.hidden) return;
    target.textContent=transfer ? money(transfer.amount)+" đến "+transfer.recipient :
      "Hãy tạo giao dịch để đối chiếu tên người nhận.";
    request("status");
  }
  document.addEventListener("wallet-view",({detail})=>{
    panel.hidden=!detail;
    transfer=["CREATED","EVALUATING","ALLOW_READY","WARN_PENDING","STEP_UP_PENDING","HELD","RETRY_REQUIRED"].includes(detail?.transfer?.state) ? detail : undefined;
    reset();
  });
  panel.ontoggle=reset;
  document.addEventListener("visibilitychange",reset);
  consent.onchange=()=>{verify.disabled=!consent.checked;};
  verify.onclick=()=>request("verify");
  withdraw.onclick=()=>request("withdraw");
  refresh.onclick=()=>request("status");
})();
