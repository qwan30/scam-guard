"use strict";
const el = id => document.getElementById(id);
const money = n => new Intl.NumberFormat("vi-VN", {style:"currency", currency:"VND"}).format(n);
const time = iso => new Date(iso).toLocaleString("vi-VN");
const titles = {
  ALLOW_READY:"Xác nhận chuyển tiền", WARN_PENDING:"Kiểm tra người nhận",
  STEP_UP_PENDING:"Xác minh danh tính", HELD:"Đang chờ xem xét",
  DENIED:"Giao dịch bị từ chối", POSTED:"Đã chuyển tiền", CANCELLED:"Đã hủy giao dịch",
  EXPIRED:"Giao dịch đã hết hạn", RETRY_REQUIRED:"Cần kiểm tra lại",
  CREATED:"Đã tạo yêu cầu", EVALUATING:"Đang kiểm tra giao dịch"
};
const errors = {
  AUTHENTICATION_REQUIRED:"Phiên đã hết hạn. Hãy đăng nhập lại.",
  STALE_CHECK:"Nội dung kiểm tra đã thay đổi. Hãy cập nhật kết quả và giao dịch.",
  CONTROL_INCOMPLETE:"Xác minh chưa hoàn tất. Hãy kiểm tra lại.",
  INSUFFICIENT_FUNDS:"Số dư không đủ. Hãy kiểm tra lại ví.",
  INVALID_AMOUNT:"Hãy kiểm tra lại số tiền.",
  VERSION_CONFLICT:"Giao dịch đã thay đổi. Hãy đọc trạng thái mới.",
  OPERATION_IN_PROGRESS:"Yêu cầu đang được xử lý. Hãy kiểm tra lại trạng thái.",
  INVALID_URL:"Liên kết không hợp lệ hoặc trỏ đến địa chỉ nội bộ."
};
let busy=false;
let context={};
let refreshNeeded=false;
const optional=id=>document.getElementById(id);
const stateTone=state=>{
  if(["POSTED","ALLOW_READY"].includes(state)) return "success";
  if(["DENIED","EXPIRED","CANCELLED"].includes(state)) return "danger";
  if(["HELD","WARN_PENDING","STEP_UP_PENDING","RETRY_REQUIRED","EVALUATING"].includes(state)) return "warning";
  return "info";
};
function updateShell(data){
  const state=data?.transfer?.state;
  const tone=data?.error ? "danger" : stateTone(state);
  const label=data?.error
    ? (errors[data.error] || "Chưa xác định kết quả")
    : data?.recipients ? "Ví sẵn sàng" : (titles[state] || "Đang kiểm tra");
  const copy=data?.error
    ? "Kiểm tra trạng thái trước khi thử lại."
    : data?.recipients ? "Kiểm tra người nhận và số tiền trước khi tiếp tục."
    : state==="POSTED" ? "Giao dịch đã được ghi sổ."
    : state==="DENIED" ? "Giao dịch chưa được thực hiện."
    : "Tiền chưa chuyển cho đến khi bạn xác nhận.";
  const chip=optional("app-status-chip") || document.querySelector(".transfer-card .state-pill");
  const headline=optional("app-status-title");
  const detail=optional("app-status-copy");
  const rail=optional("safety-rail") || document.querySelector(".safety-rail");
  if(chip){
    chip.textContent=label;
    chip.dataset.tone=tone;
  }
  if(headline) headline.textContent=label;
  if(detail) detail.textContent=copy;
  if(rail){
    rail.dataset.tone=tone;
    rail.setAttribute("aria-label",label);
  }
  const step=state ? (["POSTED","DENIED","CANCELLED","EXPIRED"].includes(state) ? 3 :
    ["ALLOW_READY","WARN_PENDING","STEP_UP_PENDING"].includes(state) ? 2 : 1) : 1;
  document.querySelectorAll("[data-step], .stepper__item").forEach((node,index)=>{
    const value=Number(node.dataset.step) || index+1;
    node.dataset.active=String(value===step);
    node.dataset.complete=String(value<step);
  });
}
function setShellBusy(value){
  const progress=optional("progress");
  const shell=optional("app-shell") || optional("workspace");
  if(progress){
    progress.textContent=value ? "Đang cập nhật trạng thái…" : "";
    progress.setAttribute("aria-busy",String(value));
  }
  if(shell) shell.dataset.busy=String(value);
}
function evidenceChanged(){
  if(!context.id) return;
  if(busy) refreshNeeded=true;
  else run("sync-transfer");
}
function button(text,action,secondary=false){
  const b=document.createElement("button");
  b.type="button";
  b.textContent=text;
  if(secondary) b.className="secondary";
  if(action==="confirm"){
    b.disabled=true;
    b.dataset.waiting="true";
    setTimeout(()=>{ delete b.dataset.waiting; b.disabled=busy; },650);
  }
  b.addEventListener("click",event=>{
    if(event.detail>1) return;
    run(action);
  });
  el("actions").append(b);
}
function render(data){
  if(data.reportChoices){
    el("check").hidden=false;
    el("privacy").hidden=false;
  }
  reportChoices(data);
  el("actions").replaceChildren();
  el("dispute").hidden=true;
  el("dispute").open=false;
  if(data.appeals) for(const entry of data.appeals) rememberAppeal(entry);
  el("support").hidden=true;
  el("support").open=false;
  el("support-result").textContent="";
  el("draft").hidden=true;
  el("detail").hidden=true;
  el("proof").hidden=true;
  el("error").textContent="";
  if(data.error){
    el("title").textContent="Cần kiểm tra trạng thái";
    el("error").textContent=errors[data.error] || "Chưa xác định kết quả. Kiểm tra trạng thái trước khi thử lại.";
    button("Kiểm tra trạng thái","open");
  }else if(data.recipients){
    context={};
    el("title").textContent="Tạo giao dịch";
    el("balance").textContent=money(data.balance);
    el("recipient").replaceChildren(new Option("Chọn người nhận",""));
    for(const [key,name] of Object.entries(data.recipients)) el("recipient").add(new Option(name,key));
    el("amount").value="";
    el("draft").hidden=false;
  }else{
    const tx=data.transfer;
    context={id:data.id,version:data.version};
    el("detail").hidden=false;
    el("title").textContent=titles[tx.state] || "Chưa xác định trạng thái";
    el("value").textContent=money(tx.state==="POSTED"?tx.amount_minor:data.amount);
    el("payee").textContent="Đến "+data.recipient;
    el("receipt").textContent=tx.state==="POSTED"?"Mã biên nhận "+tx.receipt_id+" · "+time(tx.posted_at):"";
    el("expiry").textContent=tx.expires_at?"Có hiệu lực đến "+time(tx.expires_at):"";
    if(tx.state==="DENIED"){
      el("dispute").hidden=false;
      const target={source:"transfer",resource:data.id,version:data.version};
      el("appeal-transfer").onclick=()=>submitAppeal(target);
    }
    if(tx.state==="POSTED"){
      el("support").hidden=false;
      el("support").open=Boolean(data.incident || data.incidentPending);
      el("submit-incident").hidden=Boolean(data.incident);
      el("submit-incident").textContent=data.incidentPending?"Kiểm tra lại yêu cầu":"Gửi yêu cầu hỗ trợ giao dịch này";
      if(data.incident) showReceipt(data.incident);
      else if(data.incidentPending) el("support-result").textContent=unknownIncident;
    }
    const actions=new Set(tx.allowed_actions || []);
    el("notice").textContent=tx.user_notice?.title || "";
    if(tx.state==="RETRY_REQUIRED"){
      el("notice").textContent=tx.user_notice?.message_key==="INSUFFICIENT_FUNDS_AFTER_REVIEW"
        ? "Số dư không đủ khi xác nhận sau khi duyệt. Tiền chưa chuyển. Hãy kiểm tra số dư rồi chọn Đánh giá lại hoặc hủy giao dịch."
        : "Chưa thể kiểm tra giao dịch. Tiền chưa chuyển.";
    }
    if(tx.user_notice?.recommended_next_steps?.includes("VERIFY_INDEPENDENTLY")){
      const title=el("notice").textContent.trim().replace(/([^.!?…])$/u,"$1.");
      el("notice").textContent=(title+" Hãy gọi cho người nhận qua số bạn đã biết để xác minh số tiền và tài khoản.").trim();
    }
    if(actions.has("CONFIRM")){
      if(tx.state==="ALLOW_READY"){
        el("notice").textContent=data.wasHeld
          ? "Giao dịch có thể tiếp tục. Tiền chưa chuyển. Hãy kiểm tra lại số tiền và người nhận trước khi xác nhận."
          : "Tiền chưa chuyển. "+el("notice").textContent;
      }
      if(tx.state==="STEP_UP_PENDING"){
        el("notice").textContent="Đã xác minh danh tính. Tiền chưa chuyển.";
        el("title").textContent="Xác nhận chuyển tiền";
      }
      if(tx.state==="WARN_PENDING") el("title").textContent="Đã ghi nhận xác nhận cảnh báo";
      button("Xác nhận chuyển tiền","confirm");
    }
    if(actions.has("CONFIRM_WARNING")) button("Tôi đã kiểm tra người nhận","warning-acknowledgements");
    if(actions.has("STEP_UP")) el("proof").hidden=false;
    if(actions.has("RETRY")) button("Đánh giá lại","reevaluate");
    if(actions.has("CANCEL")) button("Hủy giao dịch","cancel",true);
    if(data.incidentPending) el("actions").replaceChildren();
    else if(["POSTED","DENIED","CANCELLED","EXPIRED"].includes(tx.state)) button("Giao dịch mới","new");
    else button("Cập nhật trạng thái","refresh",true);
  }
  updateShell(data);
  document.dispatchEvent(new CustomEvent("wallet-view",{detail:data}));
  const title=optional("title");
  if(title) requestAnimationFrame(()=>title.focus({preventScroll:true}));
}
async function post(url,body){
  const response=await fetch(url,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body),signal:AbortSignal.timeout(20000)});
  const value=await response.json();
  if(!response.ok && !value.error) throw Error();
  return value;
}
async function run(action,fields={}){
  if(busy) return;
  busy=true;
  document.dispatchEvent(new CustomEvent("wallet-view"));
  document.querySelectorAll(".transfer-card button, section[aria-labelledby=title] button").forEach(b=>b.disabled=true);
  setShellBusy(true);
  try{
    const code=location.hash.slice(1);
    if(code){
      history.replaceState(null,"","/");
      await post("/start",{code});
    }
    let result=await post("/wallet",{action,...context,...fields});
    while(refreshNeeded){
      refreshNeeded=false;
      result=await post("/wallet",{action:"sync-transfer",id:context.id});
    }
    render(result);
  }catch{
    refreshNeeded=false;
    render({error:"OUTCOME_UNKNOWN"});
  }finally{
    busy=false;
    setShellBusy(false);
    document.querySelectorAll(".transfer-card button, section[aria-labelledby=title] button").forEach(b=>b.disabled=Boolean(b.dataset.waiting));
  }
}
document.addEventListener("keydown",e=>{
  if(e.repeat && (e.key==="Enter" || e.key===" ")) e.preventDefault();
});
el("draft").onsubmit=e=>{
  e.preventDefault();
  run("create",{amount:Number(el("amount").value),recipient:el("recipient").value});
};
el("proof").onsubmit=e=>{
  e.preventDefault();
  const proof=el("code").value;
  el("code").value="";
  run("step-up",{proof});
};

const templates=new Map([
  ["TRANSFER_HELD","Giao dịch đã được đưa vào hàng chờ xem xét."],
  ["TRANSFER_READY","Giao dịch đã đến bước xác nhận."],
  ["TRANSFER_DENIED","Một giao dịch đã bị từ chối."],
  ["TRANSFER_POSTED","Một giao dịch đã được ghi sổ."],
  ["TRANSFER_EXPIRED","Một giao dịch đã hết hạn."],
  ["TRANSFER_CANCELLED","Một giao dịch đã bị hủy."]
]);
const evidenceLabels=new Map([
  ["OPEN","Chuyên viên đề nghị bạn bổ sung ảnh."],
  ["FULFILLED","Đã nhận bằng chứng bổ sung."],
  ["DECLINED","Bạn đã từ chối bổ sung ảnh."],
  ["CANCELLED","Chuyên viên đã hủy yêu cầu bổ sung ảnh."],
  ["EXPIRED","Yêu cầu bổ sung ảnh đã hết hạn."]
]);
for(const [key,label] of evidenceLabels) templates.set("EVIDENCE_REQUEST_"+key,label);

const supplementText=new Map([
  ["NEW","Chọn ảnh để kiểm tra trước khi gửi."],
  ["PROCESSING","Đang kiểm tra ảnh. Vui lòng kiểm tra lại trạng thái sau ít phút."],
  ["READY","Ảnh đã qua bước kiểm tra. Bạn có muốn gửi ảnh này cho chuyên viên phụ trách không?"],
  ["REJECTED","Ảnh không đạt yêu cầu. Hãy rút lại sự đồng ý trước khi chọn ảnh khác."],
  ["FULFILLED","Đã gửi bằng chứng cho chuyên viên phụ trách."],
  ["DECLINED","Bạn đã từ chối yêu cầu."],
  ["WITHDRAWN","Bạn đã rút lại sự đồng ý kiểm tra ảnh."],
  ["EXPIRED","Đã hết hạn phản hồi."],
  ["CLOSED","Yêu cầu đã đóng."],
  ["RETRY","Quá trình tải lên bị gián đoạn. Hãy chọn lại đúng ảnh vừa tải."],
  ["UNKNOWN","Chưa xác định được kết quả. Kiểm tra lại trạng thái trước khi tiếp tục."]
]);
const supplement=id=>el("supplement-"+id);
const panel=el("supplement");
const uploadFile=supplement("file");
const consent=supplement("consent");
let requestId;
let responding=false;

function resetPicker(){
  uploadFile.value="";
  consent.checked=false;
  supplement("warning").textContent="";
  supplement("upload").disabled=true;
}
function validateFile(){
  const file=uploadFile.files[0];
  const valid=file && ["image/png","image/jpeg"].includes(file.type) && file.size>0 && file.size<=10000000;
  supplement("warning").textContent=file && !valid?"Chọn một ảnh PNG hoặc JPEG không rỗng, tối đa 10 MB.":"";
  supplement("upload").disabled=!valid || !consent.checked || responding;
  return valid && consent.checked;
}
uploadFile.onchange=()=>{
  consent.checked=false;
  validateFile();
};
consent.onchange=validateFile;

function showSupplement(data){
  const state=supplementText.has(data?.state) && !data.error ? data.state : "UNKNOWN";
  const status=supplement("status");
  status.dataset.state=state;
  status.textContent=data?.error==="AUTHENTICATION_REQUIRED" ? errors.AUTHENTICATION_REQUIRED : supplementText.get(state);
  if(data?.deadline && Number.isFinite(Date.parse(data.deadline))){
    supplement("deadline").textContent="Hạn phản hồi · "+time(data.deadline);
  }
  const known=state!=="UNKNOWN";
  supplement("picker").hidden=!(["NEW","RETRY","WITHDRAWN"].includes(state) && data.can_upload===true);
  supplement("send").hidden=state!=="READY";
  supplement("withdraw").hidden=!known || data.can_withdraw!==true;
  supplement("decline").hidden=!known || data.can_decline!==true;
  supplement("refresh").hidden=!["PROCESSING","UNKNOWN"].includes(state);
  status.focus();
}

function readUpload(file){
  return new Promise((resolve,reject)=>{
    const reader=new FileReader();
    reader.onload=()=>resolve(reader.result.split(",")[1]);
    reader.onerror=reader.onabort=()=>reject(Error());
    reader.readAsDataURL(file);
  });
}

async function respond(step){
  if(responding || !panel.open || (step==="upload" && !validateFile())) return;
  responding=true;
  const status=supplement("status");
  status.dataset.state="PENDING";
  status.textContent=step==="upload"?"Đang tải ảnh lên…":"Đang kiểm tra yêu cầu…";
  const command={action:"supplement",request:requestId,step};
  const file=uploadFile.files[0];
  resetPicker();
  supplement("picker").hidden=true;
  for(const name of ["send","withdraw","decline","refresh"]) supplement(name).hidden=true;
  supplement("close").disabled=true;
  try{
    if(step==="upload"){
      command.content=await readUpload(file);
      command.media=file.type;
      command.consent=true;
    }
    showSupplement(await post("/wallet",command));
  }catch{
    showSupplement({});
  }finally{
    responding=false;
    supplement("close").disabled=false;
  }
}
function openSupplement(id){
  requestId=id;
  supplement("ref").textContent="Mã yêu cầu · "+id;
  supplement("deadline").textContent="";
  panel.showModal();
  respond("status");
}
for(const step of ["upload","send","decline","withdraw"]) supplement(step).onclick=()=>respond(step);
supplement("refresh").onclick=()=>respond("status");
supplement("close").onclick=()=>panel.close();
panel.oncancel=event=>{if(responding) event.preventDefault();};
panel.onclose=resetPicker;

const incidentStates=new Map([
  ["RECEIVED","Đã tiếp nhận"],
  ["TRIAGED","Đã phân loại"],
  ["INVESTIGATING","Đang xem xét"],
  ["ACTION_REQUIRED","Cần bổ sung thông tin"],
  ["OUTCOME_READY","Đã có kết quả xem xét"],
  ["CLOSED","Đã đóng"]
]);
for(const [state,label] of incidentStates) templates.set("INCIDENT_"+state,"Yêu cầu hỗ trợ · "+label);
const reportStates=new Map([
  ["RECEIVED","Đã nhận báo cáo"],["TRIAGED","Đang xác minh"],["VERIFIED","Đã xác minh"],
  ["REJECTED","Báo cáo bị bác bỏ"],["INCONCLUSIVE","Chưa đủ cơ sở kết luận"],["REVOKED","Đã thu hồi"]
]);
for(const [state,label] of reportStates) templates.set("REPORT_"+state,"Báo cáo · "+label);
let reporting=false;
let recipients={};
const reportEntries=new Map();
const reportFile=el("report-file");
const reportConsent=el("report-consent");
function resetReportConsent(){
  reportConsent.checked=false;
  reportConsent.required=reportFile.files.length>0;
  el("report-permission").hidden=!reportConsent.required;
}
reportFile.onchange=resetReportConsent;
el("report-subject").onchange=resetReportConsent;
el("report-reason").onchange=resetReportConsent;
function reportChoices(data){
  if(data.reportChoices) recipients=data.reportChoices;
  const select=el("report-subject");
  const old=select.value;
  select.replaceChildren(new Option("Chọn đối tượng",""));
  if(data.transfer && data.id) select.add(new Option("Giao dịch hiện tại · "+data.id,data.id));
  for(const [id,name] of Object.entries(recipients)) select.add(new Option(name,id));
  if([...select.options].some(option=>option.value===old)) select.value=old;
  for(const entry of data.reports || []) rememberReport(entry);
}
function rememberReport(entry){
  const key=entry.subject+"/"+entry.reason;
  const row=reportEntries.get(key) || document.createElement("li");
  if(row.dataset.receipt && !entry.receipt) return;
  if(entry.receipt) row.dataset.receipt=entry.receipt;
  const button=document.createElement("button");
  button.type="button";
  button.className="secondary";
  const reason=[...el("report-reason").options].find(o=>o.value===entry.reason)?.text;
  button.textContent=entry.receipt ? "Xem báo cáo · "+entry.receipt :
    "Thử gửi lại · "+reason+" · "+(recipients[entry.subject] || entry.subject);
  button.onclick=()=>reportCommand(entry.receipt ? {action:"report-read",report:entry.receipt} :
    {action:"report-submit",subject:entry.subject,reason:entry.reason,attachment:entry.attachment===true});
  row.replaceChildren(button);
  reportEntries.set(key,row);
  el("report-history").append(row);
}
async function reportCommand(command,file){
  if(reporting) return;
  reporting=true;
  const panel=el("report-panel");
  const result=el("report-result");
  const submit=command.action==="report-submit";
  const key=command.subject+"/"+command.reason;
  if(file && (!reportConsent.checked || !["image/png","image/jpeg"].includes(file.type) ||
      !file.size || file.size>10000000)){
    result.textContent="Chọn ảnh PNG hoặc JPEG không rỗng, tối đa 10 MB và xác nhận đồng ý.";
    reporting=false;
    return;
  }
  if(submit) rememberReport(command);
  panel.querySelectorAll("button,input,select").forEach(node=>node.disabled=true);
  result.textContent="Đang kiểm tra báo cáo…";
  try{
    let data;
    if(file){
      result.textContent="Đang tải ảnh lên…";
      data=await post("/wallet",{...command,content:await readUpload(file),media:file.type,consent:true});
    }else{
      data=await post("/wallet",command);
    }
    for(let count=0;data.pending && count<30;count++){
      result.textContent="Đang kiểm tra ảnh…";
      await new Promise(resolve=>setTimeout(resolve,2000));
      data=await post("/wallet",command);
    }
    if(data.pending){
      result.textContent="Ảnh vẫn đang được kiểm tra. Chọn Thử gửi lại để tiếp tục.";
      return;
    }
    if(submit && data.rejected){
      reportEntries.get(key)?.remove();
      reportEntries.delete(key);
    }
    const attachmentErrors=new Map([
      ["TLS_REQUIRED","Cần kết nối bảo mật để gửi ảnh. Báo cáo chưa được gửi."],
      ["FILE_REQUIRED","Chọn lại ảnh ban đầu và xác nhận đồng ý để tiếp tục gửi báo cáo."],
      ["FILE_MISMATCH","Ảnh không khớp với lần gửi trước. Hãy kiểm tra lại báo cáo và ảnh đã chọn."],
      ["EVIDENCE_UNAVAILABLE","Không thể sử dụng ảnh này. Báo cáo chưa được gửi."]
    ]);
    if(attachmentErrors.has(data.error)){
      result.textContent=attachmentErrors.get(data.error);
      return;
    }
    if(data.rejected && submit){
      result.textContent=data.error==="STATE_CONFLICT"
        ? "Không thể thay đổi bằng chứng bằng cách gửi lại. Hãy tra cứu báo cáo trước bằng mã biên nhận."
        : "Không thể gửi báo cáo này. Hãy kiểm tra lại đối tượng và dấu hiệu đã chọn.";
      return;
    }
    if(data.error==="AUTHENTICATION_REQUIRED"){
      result.textContent=errors.AUTHENTICATION_REQUIRED;
      return;
    }
    if(data.error==="QUOTA_EXCEEDED"){
      result.textContent="Đã đạt giới hạn gửi báo cáo. Hãy thử lại sau một giờ.";
      return;
    }
    if(data.error==="RESOURCE_NOT_FOUND"){
      result.textContent="Không tìm thấy báo cáo hoặc đối tượng trong ví của bạn.";
      return;
    }
    if(!reportStates.has(data.status)) throw Error();
    if(submit){
      rememberReport({...command,receipt:data.id});
      if(file){
        reportFile.value="";
        resetReportConsent();
      }
    }
    el("report-id").value=data.id;
    result.textContent=reportStates.get(data.status)+" · Mã báo cáo "+data.id+". Hãy lưu mã này để tra cứu.";
  }catch{
    result.textContent=submit?"Chưa xác định kết quả. Thử gửi lại cùng báo cáo để nhận biên nhận.":"Chưa thể tra cứu. Hãy kiểm tra lại mã báo cáo.";
  }finally{
    reporting=false;
    panel.querySelectorAll("button,input,select").forEach(node=>node.disabled=false);
  }
}
el("report-form").onsubmit=event=>{
  event.preventDefault();
  const file=reportFile.files[0];
  reportCommand({action:"report-submit",subject:el("report-subject").value,
    reason:el("report-reason").value,attachment:!!file},file);
};
el("report-lookup").onsubmit=event=>{
  event.preventDefault();
  reportCommand({action:"report-read",report:el("report-id").value.trim()});
};

const delivery=new Map([["DELIVERED","Đã gửi"],["PENDING","Chờ gửi"],["FAILED","Gửi chưa thành công"]]);
let loading=false;
async function inbox(cursor="",item=null){
  if(loading) return;
  loading=true;
  const status=el("inbox-status");
  status.textContent="Đang tải thông báo…";
  el("messages").replaceChildren();
  el("older").hidden=true;
  el("latest").disabled=true;
  try{
    const command=item?{action:"ack",notification:item.id,version:item.version}:{action:"notifications"};
    const page=await post("/wallet",{...command,cursor});
    if(page.error) throw Error();
    for(const message of page.items){
      const row=document.createElement("li");
      row.textContent=templates.get(message.template_key) || "Có cập nhật mới trong ví.";
      const detail=document.createElement("small");
      detail.textContent=delivery.get(message.status) || "Chưa rõ trạng thái gửi";
      row.append(detail);
      if(message.template_key==="EVIDENCE_REQUEST_OPEN"){
        const open=document.createElement("button");
        open.type="button";
        open.textContent="Xem yêu cầu bổ sung ảnh";
        open.dataset.supplementOpen=message.id;
        open.onclick=()=>openSupplement(message.id);
        row.append(open);
      }
      if(message.acknowledged_at){
        detail.textContent+=" · Đã đọc lúc "+time(message.acknowledged_at);
      }else{
        const ack=document.createElement("button");
        ack.type="button";
        ack.className="secondary";
        ack.textContent="Đánh dấu đã đọc";
        ack.onclick=()=>inbox(cursor,message);
        row.append(ack);
      }
      el("messages").append(row);
    }
    el("older").hidden=!page.has_more;
    el("older").onclick=()=>inbox(page.next_cursor);
    status.textContent=page.items.length?"Hiển thị "+page.items.length+" thông báo.":"Chưa có thông báo.";
  }catch{
    status.textContent="Chưa cập nhật được hộp thư. Hãy xem lại thông báo mới nhất.";
  }finally{
    loading=false;
    el("latest").disabled=false;
  }
}
el("latest").onclick=()=>inbox();

const unknownIncident="Chưa xác định kết quả gửi. Hãy kiểm tra lại yêu cầu này trước khi tạo giao dịch mới.";
const stateLabel=state=>incidentStates.get(state) || "Chưa xác định";
let checking=false;
function showReceipt(id){
  context.incidentReceipt=id;
  el("submit-incident").hidden=true;
  el("support-result").textContent="Đã tiếp nhận. Mã yêu cầu "+id+". Lưu mã này để tra cứu. Dự kiến cập nhật trong 24 giờ kể từ lúc tiếp nhận (mô phỏng).";
  if(!checking && !el("reference").value) el("reference").value=id;
}
el("submit-incident").onclick=async()=>{
  if(busy) return;
  busy=true;
  const submit=el("submit-incident");
  submit.disabled=true;
  el("actions").replaceChildren();
  const result=el("support-result");
  result.textContent="Đang gửi yêu cầu…";
  try{
    const receipt=await post("/wallet",{action:"incident-submit",...context});
    if(receipt.rejected){
      result.textContent="Không thể tiếp nhận yêu cầu này. Hãy liên hệ bộ phận hỗ trợ qua kênh chính thức.";
      button("Giao dịch mới","new");
      return;
    }
    if(receipt.error || !receipt.id) throw Error();
    showReceipt(receipt.id);
    button("Giao dịch mới","new");
  }catch{
    result.textContent=unknownIncident;
    submit.textContent="Kiểm tra lại yêu cầu";
  }finally{
    busy=false;
    submit.disabled=false;
  }
};
function resetHistory(){
  el("dispute-outcome").hidden=true;
  el("dispute-outcome").open=false;
  el("timeline").replaceChildren();
  el("earlier").hidden=true;
  el("incident-state").textContent="";
}
el("reference").oninput=resetHistory;
async function lookup(cursor=""){
  if(checking) return;
  const input=el("reference");
  const id=input.value.trim();
  checking=true;
  input.readOnly=true;
  resetHistory();
  const state=el("incident-state");
  state.textContent="Đang tra cứu…";
  try{
    const response=await post("/wallet",{action:"incident-read",incident:id,cursor});
    if(response.error==="VERSION_CONFLICT"){
      state.textContent="Yêu cầu vừa được cập nhật. Hãy tra cứu lại để xem lịch sử mới nhất.";
      return;
    }
    if(response.error) throw Error();
    const {incident,timeline}=response;
    state.textContent="Trạng thái hiện tại · "+stateLabel(incident.status)+". Lịch sử từ mới đến cũ.";
    if(["CLOSED","OUTCOME_READY"].includes(incident.status)){
      el("dispute-outcome").hidden=false;
      const outcome=incident.status==="CLOSED"?incident.version-1:incident.version;
      const target={source:"incident",resource:incident.id,version:outcome};
      el("appeal-incident").onclick=()=>submitAppeal(target);
    }
    for(const event of timeline.items){
      const item=document.createElement("li");
      item.textContent=stateLabel(event.status)+" · "+time(event.at);
      el("timeline").append(item);
    }
    el("earlier").hidden=!timeline.has_more;
    el("earlier").onclick=()=>lookup(timeline.next_cursor);
  }catch{
    state.textContent="Không thể tra cứu. Kiểm tra mã yêu cầu và phiên đăng nhập rồi thử lại.";
  }finally{
    checking=false;
    input.readOnly=false;
  }
}
el("lookup").onsubmit=e=>{
  e.preventDefault();
  lookup();
};
const appealStates=new Map([
  ["SUBMITTED","Đã tiếp nhận"],
  ["ASSIGNED","Đã phân công người xem xét"],
  ["UNDER_REVIEW","Đang xem xét"],
  ["UPHELD","Giữ nguyên quyết định"],
  ["OVERTURNED","Đã thay đổi quyết định"],
  ["INCONCLUSIVE","Chưa đủ căn cứ để kết luận"],
  ["NOTIFIED","Đã gửi kết quả. Hãy kiểm tra thông báo trong ví."]
]);
for(const [state,label] of appealStates) templates.set("APPEAL_"+state,"Khiếu nại · "+label);
const receipts=new Map();
let sendingAppeal=false;
let readingAppeal=false;
function rememberAppeal(target){
  const key=JSON.stringify([target.source,target.resource,target.version]);
  const entry=receipts.get(key);
  if(entry?.id && !target.id) return;
  const row=entry?.row || document.createElement("li");
  receipts.set(key,{row,id:target.id});
  const label=target.source==="transfer"?"Giao dịch":"Yêu cầu hỗ trợ";
  const revision=target.source==="incident"?" · Kết quả số "+target.version:"";
  row.textContent=label+" "+target.resource+revision+" · ";
  const action=document.createElement("button");
  action.type="button";
  action.className="secondary";
  if(target.id){
    row.append("Mã khiếu nại "+target.id+". Lưu mã này để tra cứu sau khi rời phiên.");
    action.textContent="Xem trạng thái khiếu nại";
    action.onclick=()=>{
      if(readingAppeal) return;
      el("appeal-ref").value=target.id;
      readAppeal();
    };
  }else{
    row.append("Chưa xác định kết quả gửi.");
    action.textContent="Kiểm tra lại khiếu nại";
    action.onclick=()=>submitAppeal(target);
  }
  row.append(action);
  el("appeal-receipts").prepend(row);
}
async function submitAppeal(target){
  if(sendingAppeal) return;
  sendingAppeal=true;
  const status=el("appeal-update");
  status.textContent="Đang gửi khiếu nại…";
  el("appeals").scrollIntoView({block:"nearest"});
  try{
    const response=await post("/wallet",{action:"appeal-submit",...target});
    if(response.rejected){
      const key=JSON.stringify([target.source,target.resource,target.version]);
      if(!receipts.get(key)?.id){
        receipts.get(key)?.row.remove();
        receipts.delete(key);
      }
      status.textContent="Không thể gửi khiếu nại. Hãy kiểm tra lại quyết định mới nhất và các mã đã lưu.";
      return;
    }
    if(!response.id || response.error) throw Error();
    rememberAppeal({...target,id:response.id});
    status.textContent="Đã tiếp nhận. Dự kiến cập nhật trong 24 giờ kể từ khi tiếp nhận (mô phỏng).";
  }catch{
    rememberAppeal(target);
    status.textContent="Chưa xác định kết quả. Hãy kiểm tra lại khiếu nại này.";
  }finally{
    sendingAppeal=false;
  }
}
async function readAppeal(){
  if(readingAppeal) return;
  const ref=el("appeal-ref");
  const status=el("appeal-state");
  readingAppeal=true;
  ref.readOnly=true;
  status.textContent="Đang tra cứu…";
  try{
    const response=await post("/wallet",{action:"appeal-read",resource:ref.value.trim()});
    if(response.error || !appealStates.has(response.status)) throw Error();
    status.textContent="Khiếu nại "+response.id+" · "+appealStates.get(response.status)+". Việc xem xét không tự động chuyển hoặc hoàn tiền.";
  }catch{
    status.textContent="Không thể tra cứu khiếu nại. Kiểm tra mã và phiên đăng nhập rồi thử lại.";
  }finally{
    readingAppeal=false;
    ref.readOnly=false;
  }
}
el("appeal-ref").oninput=()=>{el("appeal-state").textContent="";};
el("appeal-lookup").onsubmit=e=>{e.preventDefault();readAppeal();};
document.addEventListener("DOMContentLoaded",()=>run("open"));
