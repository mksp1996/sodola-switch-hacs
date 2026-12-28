class SodolaSwitchCard extends HTMLElement {
 setConfig(c){if(!c.device_id)throw Error("device_id erforderlich");this.config=c;this.render();}
 set hass(h){this._hass=h;this.loadRegistry();this.render();}
 async loadRegistry(){
 const h=this._hass;if(!h||this._registryLoading||this._registry)return;
 this._registryLoading=true;
 try{this._registry=await h.callWS({type:"config/entity_registry/list"});this.render();}
 catch(e){this._registryError=true;this.render();}
 finally{this._registryLoading=false;}
 }
 getCardSize(){return 10;}
 static getStubConfig(){return {device_id:""};}
 render(){
 if(!this.config||!this._hass)return;
 const h=this._hass,d=this.config.device_id, registry=(this._registry||Object.values(h.entities||{})).filter(e=>e.device_id===d&&e.platform==="sodola_switch");
 const states=registry.map(e=>({e,s:h.states[e.entity_id]})).filter(x=>x.s);
 if(!this._registry&&this._registryLoading){const root=this.shadowRoot||this.attachShadow({mode:"open"});root.textContent="SODOLA: Entitäten werden geladen …";return;}
 const find=(suffix)=>states.find(x=>x.e.unique_id?.endsWith(suffix));
 const val=x=>x&&!["unknown","unavailable"].includes(x.s.state)?x.s.state:null;
 const number=n=>new Intl.NumberFormat("de-DE",{maximumFractionDigits:2}).format(n);
 const factors={"bit/s":1,"kbit/s":1e3,"Mbit/s":1e6,"Gbit/s":1e9,"Tbit/s":1e12,"bps":1,"kbps":1e3,"Mbps":1e6,"Gbps":1e9,"B/s":8,"kB/s":8e3,"MB/s":8e6,"GB/s":8e9,"KiB/s":8192,"MiB/s":8388608,"GiB/s":8589934592};
 const bits=x=>{const v=val(x);return v===null?NaN:Number(v)*factors[x.s.attributes.unit_of_measurement];};
 const formatRate=n=>{if(!Number.isFinite(n)||n<0)return "–";const units=["bit/s","kbit/s","Mbit/s","Gbit/s","Tbit/s"];let i=0;while(n>=1000&&i<units.length-1){n/=1000;i++;}return number(n)+" "+units[i];};
 const fmt=x=>{const v=val(x);if(v===null)return "–";const u=x.s.attributes.unit_of_measurement||"";if(Object.hasOwn(factors,u))return formatRate(bits(x));return (Number.isFinite(Number(v))?number(Number(v)):v)+(u?" "+u:"");};
 const uptime=x=>{
 const v=val(x);if(v===null)return "–";
 const factors={s:1,min:60,h:3600,d:86400,ms:0.001};
 const factor=factors[x.s.attributes.unit_of_measurement];
 const seconds=Number(v)*factor;
 if(!Number.isFinite(seconds)||seconds<0)return "–";
 const minutes=Math.floor(seconds/60+1e-8);
 return Math.floor(minutes/1440)+" T "+Math.floor(minutes%1440/60)+" Std. "+minutes%60+" Min.";
 };
 const ports=states.filter(x=>/_port_\d+_link$/.test(x.e.unique_id||"")).map(x=>({x,i:Number(x.e.unique_id.match(/_port_(\d+)_link$/)[1])})).sort((a,b)=>a.i-b.i);
 const rate=(p,k)=>find("_ports_"+p.i+"_"+k+"_rate");
 const total=k=>{const a=ports.map(p=>bits(rate(p,k))).filter(Number.isFinite);return a.length?formatRate(a.reduce((a,b)=>a+b,0)):"–";};
 const root=this.shadowRoot||this.attachShadow({mode:"open"});root.replaceChildren();
 const style=document.createElement("style");style.textContent=`
 ha-card{padding:18px;border:2px solid #e6ca35;box-shadow:0 0 15px #e6ca3566;border-radius:22px;color:var(--primary-text-color);background:var(--ha-card-background,var(--card-background-color))}
 h2,h3{color:var(--primary-text-color);margin:0 0 8px} h3{font-size:13px;text-transform:uppercase;letter-spacing:.06em} .muted{color:var(--secondary-text-color);font-size:13px}
 .fiber-module{border:1px solid var(--divider-color,#7775);border-radius:12px;padding:12px;margin:9px 0}.fiber-status{font-size:13px;font-weight:600;margin:6px 0}.fiber-module details{margin-top:10px}.fiber-module summary{cursor:pointer;font-weight:600}.fiber-module .line span:last-child{text-align:right;overflow-wrap:anywhere;min-width:0}.fiber-module .chip{min-width:0}.fiber-module strong{overflow-wrap:anywhere}
 .chips{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}.chip,.panel{background:var(--secondary-background-color);border-radius:12px;padding:10px}.panel{margin-top:12px}.face{background:linear-gradient(#292929,#111);border:1px solid #e6ca35;border-radius:14px;padding:18px 10px;display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:7px}.port{background:none;border:0;color:#ddd;cursor:pointer;padding:0;min-width:0}.jack{display:block;border:2px solid var(--led);border-radius:7px;height:34px;margin-top:5px;background:#111;box-shadow:0 0 7px var(--led);position:relative}.jack:before{content:"";position:absolute;inset:8px 5px;background:#030303;border:2px solid #444}.jack:after{content:"";position:absolute;top:3px;left:5px;width:10px;height:4px;background:var(--led);border-radius:2px}.line{display:flex;justify-content:space-between;gap:8px;padding:5px 0}.line button{background:none;border:0;color:var(--primary-text-color);cursor:pointer;text-align:left}.grid{display:grid;grid-template-columns:1fr 1fr;gap:8px}
 `;root.append(style);
 const el=(tag,txt,cls,parent)=>{const n=document.createElement(tag);if(txt!==null)n.textContent=txt;if(cls)n.className=cls;if(parent)parent.append(n);return n;};
 const card=el("ha-card",null,null,root),device=h.devices?.[d];
 el("h2",device?.name_by_user||device?.name||"SODOLA Switch",null,card);
 el("div",[device?.model,val(find("_system_firmware")),device?.configuration_url].filter(Boolean).join(" · "),"muted",card);
 if(!states.length||!states.some(x=>x.e.unique_id)){el("div","Keine vollständigen SODOLA-Entitätsdaten gefunden. Bitte mit einem Administratorkonto testen.","panel",card);return;}
 const chips=el("div",null,"chips",card);
 for(const t of ["Laufzeit "+uptime(find("_system_uptime")),"Ports "+ports.filter(p=>val(p.x)==="on").length+"/"+ports.length,"↓ "+total("rx"),"↑ "+total("tx")])el("span",t,"chip",chips);
 const face=el("div",null,"face",card);
 const more=x=>{if(x)this.dispatchEvent(new CustomEvent("hass-more-info",{detail:{entityId:x.e.entity_id},bubbles:true,composed:true}));};
 ports.forEach((p,i)=>{const speed=bits(find("_ports_"+p.i+"_speed"))/1e6;const on=val(p.x)==="on";const color=on?(speed>=10000?"#00dbe9":speed>=1000?"#63df99":"#ffa526"):"#555";const b=el("button",String(i+1),"port",face);b.style.setProperty("--led",color);b.title=p.x.s.attributes.friendly_name||"Port";el("span",null,"jack",b);b.onclick=()=>more(p.x);});
 const panel=title=>{const p=el("section",null,"panel",card);el("h3",title,null,p);return p;};
 const metrics=panel("System");const grid=el("div",null,"grid",metrics);
 for(const [label,key] of [["CPU","cpu_usage"],["RAM","memory_usage"],["CPU-Temperatur","cpu_temperature"],["Gehäuse","chassis_temperature"],["PHY","phy_temperature"],["Lüfter","fan_rpm"]]){const x=find("_metrics_"+key);const n=el("div",null,"chip",grid);el("div",label,"muted",n);el("strong",fmt(x),null,n);}
 const traffic=panel("Traffic · live");el("div","↓ "+total("rx")+"  ·  ↑ "+total("tx"),null,traffic);
 const details=panel("Portdetails");
 ports.forEach((p,i)=>{const row=el("div",null,"line",details);const b=el("button","Port "+(i+1)+" · "+fmt(find("_ports_"+p.i+"_speed")),null,row);b.onclick=()=>more(p.x);el("span","↓ "+fmt(rate(p,"rx"))+" ↑ "+fmt(rate(p,"tx")),"muted",row);});
 const optical=states.filter(x=>/_fiber_\d+_present$/.test(x.e.unique_id||"")).map(x=>({x,i:Number(x.e.unique_id.match(/_fiber_(\d+)_present$/)[1])})).sort((a,b)=>a.i-b.i);
 if(optical.length){
   const section=panel("SFP+ · Glasfaserdiagnose");
   this._fiberExpanded=this._fiberExpanded||new Set();
   optical.forEach(({x,i})=>{
     const lookup=k=>find("_fiber_"+i+"_"+k);
     const present=val(x),loss=val(lookup("loss"));
     const group=el("div",null,"fiber-module",section);
     const header=el("div",null,"line",group);
     const title=el("button","TE"+(i+1)+" · SFP+",null,header);title.onclick=()=>more(x);
     const status=el("span",present==="on"?"Modul erkannt":present==="off"?"Nicht bestückt":"Nicht verfügbar",null,header);
     status.style.color=present==="on"?"var(--success-color,#43a047)":"var(--secondary-text-color)";
     if(present!=="on")return;
     const signal=el("div",loss==="on"?"Kein optisches Signal":loss==="off"?"Optisches Signal vorhanden":"Signalstatus nicht verfügbar","fiber-status",group);
     signal.style.color=loss==="on"?"var(--error-color,#dc2626)":loss==="off"?"var(--success-color,#43a047)":"var(--secondary-text-color)";
     const data=el("div",null,"grid",group);
     for(const [label,key] of [["Temperatur","temperature"],["Spannung","voltage"],["Stromstärke","current"],["Wellenlänge","wavelength"],["TX-Leistung","tx_power"],["RX-Leistung","rx_power"]]){
       const field=lookup(key),tile=el("div",null,"chip",data);
       el("div",label,"muted",tile);el("strong",fmt(field),null,tile);
       if(field)tile.onclick=()=>more(field);
     }
     const inventory=el("details",null,null,group);
     inventory.open=this._fiberExpanded.has(i);
     el("summary","Modulinformationen",null,inventory);
     inventory.ontoggle=()=>{if(inventory.open)this._fiberExpanded.add(i);else this._fiberExpanded.delete(i);};
     for(const [label,key] of [["Transceiver","transceiver"],["Anschluss","connector"],["Ethernet-Standard","standard"],["Medium","media"],["Bitrate","bitrate"],["Hersteller-OUI","vendor_oui"],["Hersteller","vendor_name"],["Artikelnummer","vendor_part"],["Revision","vendor_revision"],["Seriennummer","vendor_serial"],["Datumscode","date_code"]]){
       const row=el("div",null,"line",inventory);el("span",label,"muted",row);
       const field=lookup(key);el("span",key==="bitrate"?fmt(field):val(field)??"–",null,row);
     }
   });
 }else if(device?.model?.toUpperCase()==="SL510S-4T2XS"){
   const section=panel("SFP+ · Glasfaserdiagnose");
   el("div","Noch keine SFP-Daten. Web-Zugang in den Integrationsoptionen prüfen und auf die nächste Abfrage warten.","muted",section);
 }

 }
}
if(!customElements.get("sodola-switch-card"))customElements.define("sodola-switch-card",SodolaSwitchCard);
window.customCards=window.customCards||[];window.customCards.push({type:"sodola-switch-card",name:"SODOLA Switch",description:"Switch-Portübersicht und Live-Telemetrie"});
