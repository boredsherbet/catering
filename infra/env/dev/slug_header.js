function handler(event) {
  //response object already exists in event, we just modify it.
  var request = event.request;
  var headers = request.headers;
  if (headers.host && headers.host.value) {
    const subdomains = host.value.split(".");
    if (subdomains.length > 0 && subdomains[0]) {
      var slug = subdomains[0];
      slug.replace(/^https?:\/\//, "");
      headers['x-tenant-slug'] = { value: slug };
    }
  }
  return request;
}
