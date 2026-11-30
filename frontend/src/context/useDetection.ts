import { useContext } from 'react';
import { DetectionContext, DetectionContextType } from './detectionTypes';

export const useDetection = (): DetectionContextType => {
  const context = useContext(DetectionContext);
  if (!context) {
    throw new Error('useDetection must be used within a DetectionProvider');
  }
  return context;
};
