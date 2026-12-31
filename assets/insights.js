// All record references stay within this HTML file. Never embed free text as markup.
const rows=data.rows, desk=$('#desk'), idx=r=>rows.indexOf(r)
const label=r=>[engines[r.agent],r.name,r.jp,r.plugin].filter(Boolean).join(' · ')
const block=(en,ja,body)=>'<section class="panel"><h2>'+dual(en,ja)+'</h2>'+body+'</section>'
const note=(a,b)=>'<div class="note2">'+dual(a,b)+'</div>'
const button=(a,b,k,v='',cls='')=>'<button type="button" class="'+cls+'" data-do="'+k+'" data-i="'+v+'">'+dual(a,b)+'</button>'
const tag=(v,w=false)=>'<span class="tag'+(w?' warn':'')+'">'+esc(v)+'</span>'
const opt=(n,v,on)=>'<option value="'+n+'" '+(on?'selected':'')+'>'+esc(v)+'</option>'
const links=x=>'<div class="flex">'+button('Compare','比較する','compare',idx(x))+button('Diagnose','診断する','lab',idx(x),'primary')+'</div>'
const named=x=>rows.filter(y=>y.name.toLowerCase()===x.name.toLowerCase())
function peers(x){return (x.similar||[]).map(s=>({row:rows.find(r=>r.id===s.id),score:s.score})).filter(s=>s.row&&s.row!==x)}
function drift(x,y){
 if(!y)return ''
 const text=x.fingerprint&&y.fingerprint&&x.fingerprint!==y.fingerprint
 const version=x.version&&y.version&&x.version!==y.version
 return [text?'Text differs / 本文差':'',version?'Version differs / 版番号差':''].filter(Boolean).join(' · ')
}
const gaps=x=>named(x).filter(y=>y.agent!==x.agent&&drift(x,y))
const listed=x=>({full:'Full / 全文提示',cut:'Shortened / 途中省略',absent:'Not listed / 未提示'})[x.listing?.state]||'Not measured / 未計測'
const changed=x=>['cut','absent'].includes(x.listing?.state)
const triggered=x=>x.after?.correction_signal>0
const names={user:'User / 本人指定',agent:'AI / AI選択',system:'System / システム',unknown:'Unknown / 不明'}
const similarText=(x)=>peers(x).map(p=>esc(label(p.row))+' · '+Number(p.score).toFixed(2)).join('<br>')||'No recorded match / 候補の記録なし'
function facts(x){
 const after=x.after,from=x.by?Object.keys(names).map(k=>names[k]+' '+esc(x.by[k]??'—')).join(' · '):'—'
 const rows2=[
 ['Requests','このスキルを使った依頼数',x.count==null?dual('No usable record','記録なし・未発動とは限りません'):esc(x.count)],
 ['Trigger source','発動元の推定',from],
 ['Correction signals','次の依頼で訂正語を検出',after?.checked?esc(after.correction_signal)+' / '+esc(after.checked)+' ('+Math.round(100*after.correction_signal/after.checked)+'%)':'Not measured / 未計測'],
 ['Claude Code list','最後に観測した提示一覧',tag(listed(x),changed(x))+(x.listing?.shown_chars!=null?' '+esc(x.listing.shown_chars)+' chars / 文字':'')],
 ['Installed copy','現在の版番号・本文の識別値',esc(x.version||'—')+' · '+esc(x.fingerprint||'—')],
 ['Similar descriptions','説明文が近いスキル',similarText(x)]]
 return '<div class="facts">'+rows2.map(([a,b,v])=>'<div><b>'+dual(a,b)+'</b><div>'+v+'</div></div>').join('')+'</div>'
}
function limits(){return '<details><summary>How to read these signals / 記録の読み方</summary>'+
 dual('Trigger source is inferred from the request. Correction signals count follow-up messages with correction words in the first 300 characters, among checkable requests only. One response can relate to several skills. This is not an error rate.','発動元は依頼文などから推定します。是正シグナルの分母は次の本人入力を確認できた依頼数、分子はその冒頭300文字で訂正語を検出した件数です。複数のスキルに同じ反応が付くことがあります。失敗率は測定していません。')+
 '<p>'+dual('The latest recorded Claude Code list and the installed files can be outside the report year. An absent listing does not prove the skill failed to run. Similarity compares descriptions within one agent (0.30 or higher, up to three).','Claude Codeの最新の提示記録と現在の配置は集計年と異なる場合があります。未提示だけで未発動とは断定できません。類似度は同じAI内の説明文を比較した値です（0.30以上、上位3件）。')+'</p></details>'}
function copies(x){
 const set=named(x)
 return '<div>'+set.map(y=>{
 const diff=drift(x,y)
 const state=x===y?'Selected / 選択中':diff||(x.fingerprint&&y.fingerprint?'Same text / 本文一致':'Text unknown / 本文判定保留')
 return '<div class="tile copy">'+tag(state,!!diff)+'<div><b>'+esc(label(y))+'</b><br>'+esc(y.version||'—')+' · '+esc(y.fingerprint||'—')+'</div>'+(x===y?'':button('Compare','比較','peer',idx(y)))+'</div>'
 }).join('')+'</div>'+dual('Only detected copies are shown. Differences do not establish which copy is newer.','検出できた同名の配置だけを表示します。本文や版番号に差があっても新旧は断定できません。')
}
const groups=[
 ['All copies','AI別の配置・履歴',()=>true],['Different copies','版ズレ',x=>gaps(x).length],
 ['Similar','類似あり',x=>peers(x).length],['Corrections','是正シグナルあり',triggered],
 ['Not listed','未提示',x=>x.listing?.state==='absent'],['Shortened','途中省略',x=>x.listing?.state==='cut'],
 ['User-triggered','本人指定あり',x=>x.by?.user],['Agent-triggered','AI選択あり',x=>x.by?.agent],['System-triggered','システム指定あり',x=>x.by?.system]]
let view='guide',back=null,scope=0,chosen=rows.findIndex(x=>gaps(x).length&&changed(x))
if(chosen<0)chosen=0
function selectRow(id,current,list,blank=false){
 return '<select id="'+id+'">'+(blank?opt(-1,'Choose a second skill / 比較相手を選択',current<0):'')+
 list.map(x=>opt(idx(x),label(x),idx(x)===current)).join('')+'</select>'
}
function picker(){
 const list=rows.filter(groups[scope][2]).sort((a,b)=>label(a).localeCompare(label(b)))
 return '<div class="duo"><label>Filter / 絞り込み<select id="scope">'+groups.map(([a,b,f],i)=>opt(i,a+' / '+b+' ('+rows.filter(f).length+')',i===scope)).join('')+'</select></label>'+
 (list.length?'<label>Skill & agent / スキルとAI'+selectRow('target',chosen,list)+'</label>':note('No records here. Change the filter.','該当する記録はありません。条件を変えてください。'))+'</div>'
}
function show(next){
 view=next
 const work=['compare','lab'].includes(view)
 $('#library').hidden=work
 desk.hidden=!work
 document.querySelectorAll('nav button').forEach(b=>b.setAttribute('aria-pressed',b.id===view))
 if(!work){ranked=view==='rank';back=null;render();return}
 stop()
 desk.innerHTML=(data.demo?tag('Sample / 架空データ',true):tag(data.year+' · Local / 端末の履歴'))+(back?button('Back to list','一覧に戻る','back'):'')+picker()+'<div id="workspace"></div>'
 if(chosen>=0&&rows[chosen])$('#workspace').innerHTML=view==='compare'?comparison():laboratory()
 else if(view==='compare')$('#workspace').innerHTML=changes()
 if($('#arena'))arena()
 if($('#actions'))plan()
}
for(const key of ['guide','rank','compare','lab'])$('#'+key).onclick=()=>{back=null;show(key)}

let second=-1
function choose(i){
 if(chosen!==i){symptom=0;checks.clear();reason=-1}
 chosen=i
 const x=rows[i]
 second=x?idx(peers(x)[0]?.row||gaps(x)[0]):-1
 reveal=false;pick=-1;testing=false
}
function changes(){
 const old=data.baselines||[],items=data.changes||[]
 const bits={added:'New / 新着',missing:'Not detected / 未検出',changed:'Changed / 変更'}
 const first=Object.keys(active).filter(a=>!old.includes(a))
 return '<details class="panel"'+(items.length&&items.length<=4?' open':'')+'><summary>Since last scan / 前回からの変化　'+(old.length?items.length:'—')+'</summary>'+
 (first.length?note('First scan: '+first.map(k=>engines[k]).join(', '),'初回は比較の基準を保存します。'):'')+
 (old.length&&!items.length?dual('No changes detected.','比較できた範囲に変更はありません。'):'')+
 items.map(v=>'<p>'+tag(bits[v.kind])+' '+esc(engines[v.agent]+' · '+v.name)+'</p>').join('')+'</details>'
}
function comparison(){
 const x=rows[chosen],y=rows[second]
 const picks=peers(x)
 return '<div class="flex">'+button('Compare skills','スキルを見比べる','scrollPair')+(y?button('Blind A/B','回答を比べる','scrollBlind','','primary'):'')+'</div>'+changes()+block('Same skill across agents','同名スキルの版ズレ',copies(x))+
 block('Compare two skills','同種スキルの比較',
 (picks.length?'<div class="flex">'+picks.map(p=>button(p.row.name+' · '+p.score.toFixed(2),'説明が近い候補','peer',idx(p.row))).join('')+'</div>':dual('No similar description found. Select a skill manually.','説明が近い候補はありません。比較相手を選べます。'))+
 '<label>Compare with / 比較相手'+selectRow('second',second,rows.filter(t=>t!==x),true)+'</label>'+
 '<div class="duo">'+[x,y].filter(Boolean).map(t=>'<div class="tile"><b>'+esc(label(t))+'</b><p>'+dual(t.desc||'—',t.jdesc)+'</p>'+facts(t)+button('Diagnose','このスキルを診断','lab',idx(t))+'</div>').join('')+'</div>'+limits())+
 (y?block('Blind A/B','スキル名を隠して回答を選ぶ','<div id="arena"></div>'):'')
}
const drafts=new Map(),preferences=new Map()
let testing=false,reveal=false,pick=-1,order=[]
const pairKey=()=>chosen+'-'+second
function shuffle(){
 order=Math.random()<.5?[chosen,second]:[second,chosen]
 reveal=false;pick=-1;testing=true;arena()
}
function arena(){
 const key=pairKey()
 if(!drafts.has(key))drafts.set(key,['','',''])
 const draft=drafts.get(key)
 const box=$('#arena')
 if(!testing){
  box.innerHTML=note('Run the same request with each skill first. Paste the two answers without names. This page never calls an AI.','先に同じ依頼を各スキルで実行し、名前を除いた回答を貼ります。ここからAIは起動しません。')+
  (data.demo&&[chosen,second].every(i=>['Meeting notes','Weekly brief'].includes(rows[i].name))&&rows[chosen].name!==rows[second].name?button('Fill sample answers','架空の回答で試す','sample'):'')+
  '<form id="answers">'+[dual('Request','両方に送った依頼文'),...[chosen,second].map(i=>dual('Answer from '+label(rows[i]),'このスキルで得た回答'))].map((v,i)=>'<label>'+v+'<textarea required maxlength="12000" data-field="'+i+'"></textarea></label>').join('')+'<button class="primary">Shuffle / 順序を混ぜて比較</button></form>'
  box.querySelectorAll('textarea').forEach((el,i)=>{el.value=draft[i];el.oninput=()=>{draft[i]=el.value;el.setCustomValidity('')}})
  $('#answers').onsubmit=e=>{e.preventDefault();const bad=draft.findIndex(v=>!v.trim());if(bad!==-1){const el=box.querySelectorAll('textarea')[bad];el.setCustomValidity('Enter text / 入力してください');el.reportValidity();return}shuffle();box.scrollIntoView()}
 }else{
  box.innerHTML='<p class="mono">'+esc(draft[0])+'</p>'+button(reveal?'Hide names':'Reveal names',reveal?'名前を隠す':'名前を表示','reveal')+
  '<div class="duo compareOutput">'+order.map((id,i)=>'<button class="pick" data-do="vote" data-i="'+id+'" aria-pressed="'+(id===pick)+'"><b>'+('AB'[i])+' · '+(reveal?esc(label(rows[id])):'Choose / 選ぶ')+'</b>'+esc(draft[id===chosen?1:2])+'</button>').join('')+'</div>'+
  (pick>=0?note('You chose '+label(rows[pick]),'選択をこの画面内に記録しました。スキルの変更・削除は行いません。'):'')+
  '<div class="flex">'+button('Shuffle again','もう一度比較','shuffle')+button('Edit answers','回答を編集','edit')+'</div>'
 }
 if(!testing&&preferences.has(key))box.insertAdjacentHTML('beforeend',note('Previous choice: '+label(rows[preferences.get(key)]),'この組で前回選んだスキルです。'))
 box.insertAdjacentHTML('beforeend',dual('Drafts and choices clear on reload.','回答と選択は再読み込みで消えます。'))
}

const reasons=['手順が複雑','選択が違う','素材が不足','依頼が曖昧','モデル特性','推論設定','会話の圧迫','指示が競合','接続と権限','版の違い','未発動']
const tips=[
['工程が多いと次の手順を探し直す場合があります。','作業を三つの段階に分け、各段階で次の一手だけ示してください。','冒頭に工程一覧を追加し、例外は該当手順の下に置く。','手順の構成','元の手順','同じ内容で見出しだけ整理した手順','要件を満たしたか、スキルの手順書を読み込んだ回数は減ったか'],
['用途の近いスキルと役割が重なっているかもしれません。','目的を一文にして、このスキルが対象にしているか先に照合してください。','対象外の例と隣接するスキルの役割を追記する。','選択スキル','今のスキル','比較で選んだ同種スキル','同じ入力で満たした要件数'],
['必要な素材が途中までしか届いていない可能性があります。','先に必要な入力を列挙し、欠けた項目を教えてください。','入力例と不足時の動作を一つずつ書く。','入力素材','現在の入力','不足した一項目だけ追加','不足に由来する誤りの数'],
['完了条件を複数の意味に解釈できた可能性があります。','最後に残すべき項目を列挙し、その有無で点検してください。','出力例に必須項目を明示する。','完了条件','元の依頼文','合格条件を一文だけ追加','必須項目の欠落数'],
['モデルによって同じ指示の優先順位が変わる場合があります。','使用するモデル名と同じ入力を記録し、結果だけを比較してください。','モデル固有の前提と共通の手順を分ける。','モデル','現在のモデル','同じ設定に対応する別モデル','共通の基準を満たした数'],
['推論の深さが作業の難しさに合わなかった可能性があります。','評価基準と入力を固定し、推論の設定だけを比べてください。','複雑な判断には検証例を添える。','推論設定','現在の設定','同一モデルで深さを一段階変更','見落としの数と所要時間'],
['長い会話で先の指示を参照し直した可能性があります。占有率は測れていません。','この依頼に必要な前提と完了条件を先に短くまとめてください。','再開時に参照する要点を冒頭に置き、長い補足は分ける。','会話の履歴','現在の会話','同じ必須資料で新しい会話','スキルの手順書を読み込んだ回数と要件の欠落数'],
['同じ依頼で別の手順も参照すると、出力条件が重なることがあります。','適用する指示と相反する条件を先に列挙してください。','優先順位と他の手順への引き渡し条件を明示する。','補助手順','二つの手順を指定','任意の補助手順だけ外す','出力条件の矛盾数'],
['参照先に接続できず、読み込みを再試行した可能性があります。','権限を変えずに対象の読み取り可否とエラーの種類だけ確認してください。','接続失敗時に止める条件と再開方法を加える。','接続先','同じ入力の元ファイル','内容が一致する許可済みの手元の写し','読み取り成否と再試行数'],
['同名でも本文や版番号が異なることがあります。実行時に古かったとは限りません。','この作業で使った版と、比較対象の版を照合してください。','版と変更点を先頭に明記する。','スキルの版','現在の版','同じAIで比較対象の版','期待する動作の一致数'],
['呼び出されなかった場合と、記録が残らなかった場合があります。','利用するスキル名を明示し、どの手順を使ったか示してください。','説明の冒頭に発動の手掛かりと対象外の依頼を書く。','明示指定','通常の依頼','同じ依頼にスキル名のみ付加','同じ記録元で発動が確認できるか']]
const enReasons=['Complex instructions','Wrong skill','Missing input','Ambiguous request','Model choice','Reasoning depth','Conversation context','Conflicting instructions','Access or connectivity','Different versions','Skill may not have run']
const english=[
 ['Show one next step at each stage.','Group the steps under clear headings.','Instruction structure','Current instructions','Same content with clearer headings','Requirements met and repeated reads'],
 ['Check whether the skill covers my goal.','Add exclusions and related skills.','Selected skill','Current skill','A similar skill from Compare','Requirements met'],
 ['List missing inputs first.','Show a minimal input example.','Input material','Current input','Add one missing item','Input-related errors'],
 ['List the required output fields and verify them.','Document required fields.','Acceptance criteria','Original request','Add one success criterion','Missing fields'],
 ['Record the model and use the same input.','Separate model-specific notes.','Model','Current model','Another compatible model','Requirements met'],
 ['Keep the input and scoring rule fixed.','Add a verification example.','Reasoning setting','Current level','One level higher or lower','Omissions and elapsed time'],
 ['Summarize only the necessary context first.','Put prerequisites at the top.','Conversation history','Current thread','Fresh thread with the same materials','Missing requirements'],
 ['List competing instructions before starting.','State which instruction to follow first.','Helper skill','With helper','Without helper','Conflicting outputs'],
 ['Report whether the input is readable without changing permissions.','Explain how to resume after a failed connection.','Input location','Original file','Authorized identical local copy','Read success and retries'],
 ['Compare the versions used for the task.','Document version changes.','Skill version','Current version','Other version, same agent','Expected behavior'],
 ['Use this named skill and identify the steps you followed.','Explain when to invoke this skill.','Explicit skill name','Original request','Add the skill name only','Recorded activation']]
const explanations=[
 'Many steps can lead the agent to reread instructions.',
 'Another skill may cover the same task.',
 'The agent may have received incomplete inputs.',
 'The request may allow several interpretations of success.',
 'Different models can give different weight to the same instruction.',
 'The reasoning setting may not suit this task.',
 'Earlier context may have been revisited. Token use was not measured.',
 'Another skill may specify conflicting output requirements.',
 'A failed connection can trigger retries.',
 'The installed copies may differ. The version used at execution time is unknown.',
 'A missing entry can mean either no invocation or incomplete records.']
const symptoms=[['Unexpected output','結果が期待と違う',[3,2,1]],['Skill not used','AIがスキルを使わない',[10,1,9]],['Repeated reads','AIが手順書を何度も読む',[0,6,7]],['Different across agents','AIごとに回答が違う',[9,4,5]],['Stopped midway','途中で止まった',[8,2,6]]]
const signals=[['Connection error','接続エラーが出た',8],['Context compacted','会話が圧縮された',6],['Input missing','必要な素材が欠けていた',2],['No success criteria','完了条件を指定しなかった',3],['Instructions conflicted','指示が食い違った',7],['No skill call in this task','今回の履歴に発動記録がなかった',10]]
let symptom=0,checks=new Set(),reason=-1
function candidates(x){
 const scores=reasons.map((_,i)=>({i,score:0,proof:[]}))
 function add(i,n,en,ja){scores[i].score+=n;scores[i].proof.push(dual(en,ja))}
 symptoms[symptom][2].forEach(i=>add(i,1,'Related to your selected symptom.','選んだ症状から考えられる候補です。'))
 if(gaps(x).length)add(9,3,'A same-name copy differs. Check which one ran.','他のAIに同名で本文や版の異なる手順書があります。実行時の版は別途照合してください。')
 if(peers(x).length)add(1,1,'A similar skill is available.','説明が近い候補があります。')
 if(changed(x))add(10,2,'The Claude Code list shows: '+listed(x),'説明の提示状態から、選ばれにくかった可能性があります。')
 if(x.peers?.length)add(7,1,'Used together: '+x.peers.slice(0,2).join(', '),'同じ依頼で別のスキルも使われました。競合したかは別途確認が必要です。')
 if(triggered(x))add(3,1,'Correction words: '+x.after.correction_signal+'/'+x.after.checked,'訂正語を検出。まず依頼文の条件と実際の出力を照合します。')
 if(x.by?.agent>0&&peers(x).length)add(1,1,'AI-selected requests: '+x.by.agent,'AIが選んだと推定される依頼があります。今回選んだスキルを照合してください。')
 for(const j of checks)add(signals[j][2],4,'You reported: '+signals[j][0],signals[j][1]+'（本人入力）')
 return scores.sort((a,b)=>b.score-a.score||a.i-b.i)
}
function laboratory(){
 const x=rows[chosen],sorted=candidates(x)
 if(reason<0)reason=sorted[0].i
 const cards=sorted.slice(0,3).map(({i,score,proof})=>'<div class="candidate">'+tag(score>=5?'High / 高':score>=2?'Medium / 中':'Low / 低',score>=5)+'<b>'+dual(enReasons[i],reasons[i])+'</b><p>'+proof.join('</p><p>')+'</p>'+button('See fixes','改善案を見る','reason',i)+'</div>').join('')
 return block('What went wrong?','何が起きましたか？','<div class="choices">'+symptoms.map(([a,b],i)=>button(a,b,'symptom',i,i===symptom?'primary':'')).join('')+'</div>'+
 '<details '+(checks.size?'open':'')+'><summary>Add observations / 今回の状況を補足</summary>'+signals.map(([a,b],i)=>'<label><input type="checkbox" data-evidence="'+i+'" '+(checks.has(i)?'checked':'')+'> '+esc(a+' / '+b)+'</label>').join('')+'</details>')+
 block('L1 · Evidence','記録から確認できること',tag(data.demo?'Sample / 架空のデータ':data.year+' · Local / 端末の履歴')+
 tag(gaps(x).length?'Different copies / 版ズレあり':'No confirmed drift / 版ズレの検出なし',!!gaps(x).length)+
 tag(listed(x),changed(x))+facts(x)+limits()+'<details><summary>Compare copies / 配置ごとの版を確認</summary>'+copies(x)+'</details>'+button('Compare skills','比較へ','compare',chosen))+
 block('L2 · Possible causes','11原因から優先して調べる候補',dual('High, medium and low describe evidence strength, not probability. A yearly pattern cannot establish the cause of one response.','高・中・低は根拠の強さの目安です。年間の記録だけで今回の原因は断定できません。')+
 '<details><summary>How suggestions are ranked / 候補の並べ方</summary>'+dual('Add 4 for a matching observation, 3 for a different copy, 2 for an absent or shortened listing and 1 per other clue. High starts at 5, medium at 2. These are heuristic weights.','今回の補足に一致すると4点、版ズレは3点、未提示・途中省略は2点、症状などその他の手掛かりは各1点。5点以上が高、2点以上が中です。仮の重みで、原因の確率を示しません。')+'</details>'+cards+
 '<label>All 11 causes / 11原因から選ぶ<select id="reason">'+reasons.map((s,i)=>opt(i,(i+1)+' · '+enReasons[i]+' / '+s,reason===i)).join('')+'</select></label><div id="actions"></div>')+'<div id="experiment"></div>'
}
function plan(){
 const i=reason,e=english[i],j=tips[i],pair=k=>dual(e[k],j[k+1])
 $('#reason').value=i
 $('#actions').innerHTML='<h3>'+dual(enReasons[i],reasons[i])+'</h3><p>'+dual(explanations[i],j[0])+'</p><div class="duo"><div class="tile"><b>Prompt / 依頼文に追加</b><p>'+pair(0)+'</p></div><div class="tile"><b>Skill edit / 手順書の修正案</b><p>'+pair(1)+'</p></div></div>'
 $('#experiment').innerHTML=block('L3 · Change one variable','一つの条件だけを変える実験',
 '<b>'+pair(2)+'</b><div class="duo"><p class="tile">A · '+pair(3)+'</p><p class="tile">B · '+pair(4)+'</p></div>'+
 dual('Hold everything else fixed. Run each condition once. Compare: '+e[5],'他の条件を固定し、各1回。比べる項目は「'+j[6]+'」です。')+
 note('This opens a local worksheet only. External runs require separate approval for the destination, data and cost.','ここでは結果の記入欄だけを開きます。AIは実行しません。外部実行前には送信先・入力内容・費用の承認が必要です。')+
 '<label><input type="checkbox" id="confirm"> Approve this plan / この比較計画を承認</label><button id="prepare" disabled>Open worksheet / 結果を記入する</button><div id="worksheet"></div>')
 $('#confirm').onchange=e=>{$('#prepare').disabled=!e.target.checked;if(!e.target.checked)$('#worksheet').innerHTML=''}
 $('#prepare').onclick=()=>{
  if(!$('#confirm').checked||$('#record'))return
  $('#worksheet').innerHTML='<form id="record">'+dual('Changing the plan or leaving this view clears these notes.','条件の変更や画面の移動で入力は消えます。')+'<div class="duo"><label>A · '+pair(3)+'<textarea required id="resultA"></textarea></label><label>B · '+pair(4)+'<textarea required id="resultB"></textarea></label></div><button>Compare results / 結果を並べる</button></form><div id="outcome"></div>'
  $('#record').onsubmit=e=>{e.preventDefault();$('#outcome').innerHTML='<div class="duo mono"><p class="tile">A · '+esc($('#resultA').value)+'</p><p class="tile">B · '+esc($('#resultB').value)+'</p></div>'+note('One pair cannot establish causality.','1組の結果だけでは原因を断定できません。')}
 }
}

function jump(where,i){
 if($('dialog').open){
  $('dialog').close()
  back=[view,window.scrollY]
 }
 if(!groups[scope][2](rows[i]))scope=0
 if(chosen!==i)choose(i)
 show(where)
 $('nav').scrollIntoView()
}
desk.addEventListener('change',e=>{
 const el=e.target
 if(el.id==='scope'){scope=+el.value;choose(rows.findIndex(groups[scope][2]));show(view)}
 if(el.id==='target'){choose(+el.value);show(view)}
 if(el.id==='second'){second=+el.value;testing=false;show(view)}
 if(el.id==='reason'){reason=+el.value;plan()}
 if(el.hasAttribute('data-evidence')){
  const n=+el.dataset.evidence
  el.checked?checks.add(n):checks.delete(n)
  reason=-1;show(view)
 }
})
document.addEventListener('click',e=>{
 const b=e.target.closest('button[data-do]')
 if(!b)return
 const k=b.dataset.do,i=+b.dataset.i
 if(k==='back'){let [v,y]=back;show(v);window.scrollTo(0,y)}
 if(k==='compare'||k==='lab')jump(k,i)
 if(k==='scrollPair')$('#second').closest('section').scrollIntoView()
 if(k==='scrollBlind')$('#arena').closest('section').scrollIntoView()
 if(k==='peer'){second=i;testing=false;show(view);$('#second').closest('section').scrollIntoView()}
 if(k==='symptom'){symptom=i;reason=-1;show(view)}
 if(k==='reason'){reason=i;plan();$('#actions').scrollIntoView()}
 if(k==='sample'){
  const examples={'Meeting notes':'Decision: launch Friday. Owner: Lee. / 金曜公開に決定。担当はリー。','Weekly brief':'This week we agreed on a Friday launch led by Lee. / 今週はリー担当で金曜公開を決めた。'}
  drafts.set(pairKey(),['Summarize the launch meeting. / 公開会議を要約して。',examples[rows[chosen].name],examples[rows[second].name]])
  arena()
 }
 if(k==='vote'){pick=i;preferences.set(pairKey(),i);reveal=true;arena()}
 if(k==='reveal'){pick=-1;reveal=!reveal;arena()}
 if(k==='shuffle')shuffle()
 if(k==='edit'){testing=false;arena()}
})
choose(chosen)
