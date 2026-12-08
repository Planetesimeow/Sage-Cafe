// Refresh the offline dialogue bank explicitly, using a key file outside this project.
import {readFile, writeFile, rename} from 'node:fs/promises';
import {parseArgs} from 'node:util';
import {periods,generateBatch} from '../../hosting/sites/worker/greetings.mjs';
const {values} = parseArgs({options:{'key-file':{type:'string'},out:{type:'string'}}});
if (!values['key-file'] || !values.out) throw new Error('Use --key-file <private file> --out <greeting-stock.js>');
const key=(await readFile(values['key-file'],'utf8')).trim().replace(/^(?:export )?DEEPSEEK_API_KEY=/,'').replace(/^["']|["']$/g,'');
if (!key || /\s/.test(key)) throw new Error('Invalid key file format');
const bank={};
for (const [id,period] of periods) {
  bank[id]=(await generateBatch(period,key)).poses;
  console.log(id,bank[id].map(group=>group.length).join('/'));
}
const temp=values.out+'.'+process.pid+'.tmp';
await writeFile(temp,"'use strict';\nwindow.ShioriGreetingStock = "+JSON.stringify(bank,null,2)+";\n",{flag:'wx'});
await rename(temp,values.out);
