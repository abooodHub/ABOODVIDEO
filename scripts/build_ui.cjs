const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const source = path.join(root, 'ui-src');
const read = file => fs.readFileSync(file,'utf8').replaceAll('\r\n','\n');
const bundles = new Map();
for (const page of fs.readdirSync(source, {withFileTypes:true}).filter(d=>d.isDirectory())) {
    const folder = path.join(source,page.name);
    const seen = new Set();
    function assemble(name) {
        if (seen.has(name)) throw Error('Duplicate or circular include '+page.name+'/'+name);
        seen.add(name);
        let code = read(path.join(folder,name));
        if (name.endsWith('.mjs')) code = code.replace(/^export \{ [\w, ]+ \};$/m,'');
        return code.replace(/\/\* @include (\w+)(\.mjs)? \*\//g, (_,key,ext) =>
            assemble(key+(ext||'.js')));
    }
    const code = '// Generated from Platform/ui-src/'+page.name+' by tools/build_ui.cjs\n'+assemble('entry.js');
    for (const file of fs.readdirSync(folder)) {
        if (/\.m?js$/.test(file) && !seen.has(file)) throw Error('Unused source '+file);
    }
    new vm.Script(code,{filename:page.name+'.js'});
    const target = path.join(root,'backend/app/static/js',page.name+'.js');
    if (process.argv.includes('--check') && read(target)!==code) throw Error('Rebuild '+target);
    bundles.set(target,code);
}
if(!process.argv.includes('--check')) for(const [target,code] of bundles) fs.writeFileSync(target,code);
console.log(bundles.size+' UI bundles validated');
