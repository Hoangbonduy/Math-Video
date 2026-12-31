const ts=require('typescript');const fs=require('fs');
const request=JSON.parse(fs.readFileSync(0,'utf8'));const source=request.source;
const tree=ts.createSourceFile('scene.tsx',source,ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX);
const errors=tree.parseDiagnostics.map(x=>ts.flattenDiagnosticMessageText(x.messageText,' '));
let exported=false;
const allowed=new Set(['react','remotion','./kit']);
const banned=new Set(['require','eval','Function','fetch','XMLHttpRequest','WebSocket','Worker','process','global','globalThis','window','document','localStorage','sessionStorage','navigator','Date','setTimeout','setInterval','requestAnimationFrame','crypto']);
const assets=new Set((request.assets||[]).map(a=>a.path));
function visit(n){
 if(ts.isImportDeclaration(n)&&(!n.moduleSpecifier||!allowed.has(n.moduleSpecifier.text)))errors.push('Import only react, remotion or ./kit');
 if(ts.isExportDeclaration(n)&&n.moduleSpecifier)errors.push('Re-exports are not supported');
 if(ts.isIdentifier(n)&&banned.has(n.text))errors.push('Forbidden operation: '+n.text);
 if(ts.isPropertyAccessExpression(n)&&['random','constructor','__proto__','prototype'].includes(n.name.text))errors.push('Forbidden attribute: '+n.name.text);
 if(ts.isCallExpression(n)&&n.expression.kind===ts.SyntaxKind.ImportKeyword)errors.push('Dynamic import is forbidden');
 if(ts.isJsxAttribute(n)&&['src','href','srcSet'].includes(n.name.text))errors.push('External media is unsupported; use SVG and approved inline assets');
 if((ts.isFunctionDeclaration(n)&&n.name?.text==='GeneratedScene'||ts.isVariableStatement(n)&&n.declarationList.declarations.some(d=>d.name.getText(tree)==='GeneratedScene'))&&n.modifiers?.some(m=>m.kind===ts.SyntaxKind.ExportKeyword))exported=true;
 ts.forEachChild(n,visit);
}visit(tree);if(!exported)errors.push('Expected export const/function GeneratedScene');
console.log(JSON.stringify({valid:!errors.length,errors:[...new Set(errors)]}));
