// Existing feature regressions enter the same sections through the new two-level
// navigation. Landing-page defaults and disclosure behavior have dedicated tests.
const assert = require('assert');
const areas = {
 setup:'manage', server:'manage', build:'manage', files:'manage',
 gameplay:'customize', spire:'customize', bots:'customize', appearance:'customize', database:'customize',
 client:'settings', fixes:'settings', logs:'settings', theme:'settings', play:'play'
};
async function openDetails(page, selector) {
 const details=page.locator(selector);
 if(await details.count() && await details.isVisible() && await details.getAttribute('open')===null)
  await details.locator(':scope > summary').click();
}
async function openDrawer(page, button, panel) {
 const toggle=page.locator(button);
 if(!await page.locator(panel).isVisible())await toggle.click();
 assert.equal(await toggle.getAttribute('aria-expanded'),'true',button+' reports it is expanded');
 assert(await page.locator(panel).isVisible(),panel+' is accessible from the header');
}
const openControls=page=>openDrawer(page,'#controls-toggle','.runtime-toolbar');
const openWorldDrawer=page=>openDrawer(page,'#world-toggle','#profile-drawer');
async function switchWorld(page, profile) {
 await openWorldDrawer(page);
 await page.selectOption('#world-profile',profile);
 // Wait for the actual reload before reading the newly active profile.
 await Promise.all([page.waitForEvent('load'),page.click('#switch-profile')]);
 await page.waitForFunction(expected=>activeProfile===expected&&document.body.dataset.profile===expected,profile);
}
async function openTab(page, name) {
 assert(areas[name], 'Known launcher section: '+name);
 await page.locator('.primary-nav [data-area="'+areas[name]+'"]').click();
 if(name!=='play')await page.locator('.secondary-nav [data-tab="'+name+'"]').click();
 if(name==='setup'){
  for(const group of ['imports','runtime','server','client','final']){
   await openDetails(page,'#setup-group-'+group);
   await openDetails(page,'#setup-manual-'+group);
  }
  await openDetails(page,'#setup-advanced-build');
  await openDetails(page,'#setup-tools');
 }
 if(name==='build')await openDetails(page,'#build-tools');
}
async function openClientOptions(page) {
 await openDetails(page,'#client-options');
 await openDetails(page,'#preferences-recommended');
 await openDetails(page,'#preferences-experiments');
}
async function revealControl(page, id) {
 await page.evaluate(id=>window.navigateToControl(id),id);
}
module.exports={switchWorld,openControls,openWorldDrawer,openTab,openDetails,openClientOptions,revealControl};
