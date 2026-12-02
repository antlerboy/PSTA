// Deliberately disabled until the PSTA appoints an owner and approves a service.
// No remote request, account, storage, notification, or synthetic activity.
export function discussionLink(resource, config = {enabled:false}) {
  if (!config.enabled) return {kind:'handoff', href:'/community/case-clinics/', label:'Discuss a live case with a facilitator'};
  if (config.provider !== 'discourse' || !config.baseUrl || !config.resourceTopics) throw new Error('Approved forum mapping is required');
  const base = new URL(config.baseUrl);
  if (base.protocol !== 'https:' || base.username || base.password || base.pathname !== '/') throw new Error('Unsafe forum origin');
  const topic = config.resourceTopics[resource.id];
  if (!Number.isSafeInteger(topic) || topic < 1) return {kind:'handoff', href:'/contribute/', label:'Propose a discussion for editorial review'};
  return {kind:'discussion', href:new URL('t/' + topic, base).href, label:'Read the moderated resource discussion'};
}
