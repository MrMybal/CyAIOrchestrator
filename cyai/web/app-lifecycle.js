// Preserve edits when an accepted update asks the host to close normally.
window.prepareForApplicationClose=function(){
 if(typeof rememberDraft==='function')rememberDraft();
 const editorOpen=!!document.querySelector('dialog.annotation-modal[open]');
 const graphDirty=typeof methodEditor!=='undefined'&&methodEditor.dirty;
 if(editorOpen||graphDirty){
  toast(ui('Enregistrez et fermez les éditeurs ouverts avant de quitter.'));
  return false;
 }
 return true;
};