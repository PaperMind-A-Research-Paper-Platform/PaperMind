import React, { useEffect, useState } from 'react';

const API_BASE = '';

export function ProtectedImage({ token, documentId, assetPath, alt, className }) {
  const [url, setUrl] = useState('');
  useEffect(() => {
    let objectUrl = '';
    let active = true;
    const encodedPath = String(assetPath || '').split('/').map(encodeURIComponent).join('/');
    fetch(API_BASE + '/documents/' + encodeURIComponent(documentId) + '/assets/' + encodedPath, {
      headers: { Authorization: 'Bearer ' + token },
    }).then((response) => {
      if (!response.ok) throw new Error('Could not load image');
      return response.blob();
    }).then((blob) => {
      if (!active) return;
      objectUrl = URL.createObjectURL(blob); setUrl(objectUrl);
    }).catch(() => { if (active) setUrl(''); });
    return () => { active = false; if (objectUrl) URL.revokeObjectURL(objectUrl); };
  }, [token, documentId, assetPath]);
  return url ? <img className={className} src={url} alt={alt} loading="lazy" /> : null;
}

export default ProtectedImage;
