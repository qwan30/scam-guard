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
  CONTROL_INCOMPLETE:"Xác minh chưa hoàn tất. Hãy kiểm tra lại.",
  INSUFFICIENT_FUNDS:"Số dư không đủ. Hãy kiểm tra lại ví.",
  INVALID_AMOUNT:"Hãy kiểm tra lại số tiền.",
  VERSION_CONFLICT:"Giao dịch đã thay đổi. Hãy đọc trạng thái mới.",
  OPERATION_IN_PROGRESS:"Yêu cầu đang được xử lý. Hãy kiểm tra lại trạng thái."
};
let busy=false;
let context={};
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
  el("actions").replaceChildren();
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
    const actions=new Set(tx.allowed_actions || []);
    el("notice").textContent=tx.state==="RETRY_REQUIRED"?"Chưa thể kiểm tra giao dịch. Tiền chưa chuyển.":tx.user_notice?.title || "";
    if(tx.user_notice?.recommended_next_steps?.includes("VERIFY_INDEPENDENTLY")){
      el("notice").textContent+=" Hãy gọi cho người nhận qua số bạn đã biết để xác minh số tiền và tài khoản.";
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
    if(["POSTED","DENIED","CANCELLED","EXPIRED"].includes(tx.state)) button("Giao dịch mới","new");
    else button("Cập nhật trạng thái","refresh",true);
  }
  el("title").focus();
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
  document.querySelectorAll("section[aria-labelledby=title] button").forEach(b=>b.disabled=true);
  el("progress").textContent="Đang kiểm tra…";
  try{
    const code=location.hash.slice(1);
    if(code){
      history.replaceState(null,"","/");
      await post("/start",{code});
    }
    render(await post("/wallet",{action,...context,...fields}));
  }catch{
    render({error:"OUTCOME_UNKNOWN"});
  }finally{
    busy=false;
    el("progress").textContent="";
    document.querySelectorAll("section[aria-labelledby=title] button").forEach(b=>b.disabled=Boolean(b.dataset.waiting));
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
run("open");

const templates=new Map([
  ["TRANSFER_HELD","Giao dịch đã được đưa vào hàng chờ xem xét."],
  ["TRANSFER_READY","Giao dịch đã đến bước xác nhận."],
  ["TRANSFER_DENIED","Một giao dịch đã bị từ chối."],
  ["TRANSFER_POSTED","Một giao dịch đã được ghi sổ."],
  ["TRANSFER_EXPIRED","Một giao dịch đã hết hạn."],
  ["TRANSFER_CANCELLED","Một giao dịch đã bị hủy."]
]);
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
