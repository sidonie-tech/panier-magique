// Chiffrement du Panier Magique — JavaScript pur (même format que chiffrement.py)
// Fonctionne sans crypto.subtle (donc aussi sur un réseau local en HTTP).
(function(global){
  "use strict";
  const K=new Uint32Array([
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
    0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
    0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
    0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
    0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
    0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2]);
  function ror(x,n){return (x>>>n)|(x<<(32-n));}
  function concat(a,b){const o=new Uint8Array(a.length+b.length); o.set(a,0); o.set(b,a.length); return o;}

  function sha256(msg){
    const l=msg.length, bitLen=l*8, withOne=l+1;
    const pad=((56-(withOne%64))+64)%64, total=withOne+pad+8;
    const buf=new Uint8Array(total); buf.set(msg,0); buf[l]=0x80;
    const dv=new DataView(buf.buffer);
    dv.setUint32(total-8, Math.floor(bitLen/0x100000000)); dv.setUint32(total-4, bitLen>>>0);
    const H=new Uint32Array([0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19]);
    const w=new Uint32Array(64);
    for(let i=0;i<total;i+=64){
      for(let t=0;t<16;t++) w[t]=dv.getUint32(i+t*4);
      for(let t=16;t<64;t++){
        const s0=ror(w[t-15],7)^ror(w[t-15],18)^(w[t-15]>>>3);
        const s1=ror(w[t-2],17)^ror(w[t-2],19)^(w[t-2]>>>10);
        w[t]=(w[t-16]+s0+w[t-7]+s1)>>>0;
      }
      let a=H[0],b=H[1],c=H[2],d=H[3],e=H[4],f=H[5],g=H[6],h=H[7];
      for(let t=0;t<64;t++){
        const S1=ror(e,6)^ror(e,11)^ror(e,25), ch=(e&f)^((~e)&g);
        const t1=(h+S1+ch+K[t]+w[t])>>>0;
        const S0=ror(a,2)^ror(a,13)^ror(a,22), maj=(a&b)^(a&c)^(b&c);
        const t2=(S0+maj)>>>0;
        h=g;g=f;f=e;e=(d+t1)>>>0;d=c;c=b;b=a;a=(t1+t2)>>>0;
      }
      H[0]=(H[0]+a)>>>0;H[1]=(H[1]+b)>>>0;H[2]=(H[2]+c)>>>0;H[3]=(H[3]+d)>>>0;
      H[4]=(H[4]+e)>>>0;H[5]=(H[5]+f)>>>0;H[6]=(H[6]+g)>>>0;H[7]=(H[7]+h)>>>0;
    }
    const out=new Uint8Array(32), odv=new DataView(out.buffer);
    for(let i=0;i<8;i++) odv.setUint32(i*4,H[i]>>>0);
    return out;
  }

  function hmacSha256(key,msg){
    if(key.length>64) key=sha256(key);
    const ip=new Uint8Array(64), op=new Uint8Array(64);
    for(let i=0;i<64;i++){const k=i<key.length?key[i]:0; ip[i]=k^0x36; op[i]=k^0x5c;}
    return sha256(concat(op, sha256(concat(ip,msg))));
  }

  function pbkdf2(pass,salt,iters,dklen){
    const blocks=Math.ceil(dklen/32), out=new Uint8Array(blocks*32);
    for(let b=1;b<=blocks;b++){
      const bi=new Uint8Array(4); new DataView(bi.buffer).setUint32(0,b);
      let u=hmacSha256(pass, concat(salt,bi));
      const t=u.slice();
      for(let i=1;i<iters;i++){ u=hmacSha256(pass,u); for(let j=0;j<32;j++) t[j]^=u[j]; }
      out.set(t,(b-1)*32);
    }
    return out.slice(0,dklen);
  }

  const MAGIC=new Uint8Array([0x50,0x4d,0x43,0x48,0x49,0x46,0x46,0x52,0x31,0x0a]); // PMCHIFFR1 + saut de ligne
  const ITER=100000;

  function fluxXor(data,encKey,nonce){
    const out=new Uint8Array(data.length); let i=0,ctr=0;
    const base=concat(encKey,nonce);
    while(i<data.length){
      const cb=new Uint8Array(8); new DataView(cb.buffer).setUint32(4,ctr>>>0);
      const bloc=sha256(concat(base,cb));
      const n=Math.min(32,data.length-i);
      for(let k=0;k<n;k++) out[i+k]=data[i+k]^bloc[k];
      i+=n; ctr++;
    }
    return out;
  }
  function alea(n){const a=new Uint8Array(n);
    if(global.crypto&&global.crypto.getRandomValues) global.crypto.getRandomValues(a);
    else for(let i=0;i<n;i++) a[i]=Math.floor(Math.random()*256);
    return a;}
  function utf8(s){return new TextEncoder().encode(s);}

  function chiffrer(data,passe){
    const sel=alea(16), nonce=alea(8);
    const cle=pbkdf2(utf8(passe),sel,ITER,64);
    const ct=fluxXor(data,cle.slice(0,32),nonce);
    const mac=hmacSha256(cle.slice(32,64), concat(concat(sel,nonce),ct));
    return concat(concat(concat(concat(MAGIC,sel),nonce),mac),ct);
  }
  function dechiffrer(blob,passe){
    for(let i=0;i<MAGIC.length;i++) if(blob[i]!==MAGIC[i]) throw new Error("format inconnu");
    let o=MAGIC.length;
    const sel=blob.slice(o,o+16), nonce=blob.slice(o+16,o+24), mac=blob.slice(o+24,o+56), ct=blob.slice(o+56);
    const cle=pbkdf2(utf8(passe),sel,ITER,64);
    const att=hmacSha256(cle.slice(32,64), concat(concat(sel,nonce),ct));
    for(let i=0;i<32;i++) if(mac[i]!==att[i]) throw new Error("mot de passe incorrect");
    return fluxXor(ct,cle.slice(0,32),nonce);
  }

  global.CryptoPM={sha256,hmacSha256,pbkdf2,chiffrer,dechiffrer};
  if(typeof module!=="undefined") module.exports=global.CryptoPM;
})(typeof window!=="undefined"?window:globalThis);
